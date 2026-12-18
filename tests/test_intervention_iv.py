"""Synthetic message compatibility only. No network, no research records."""
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from research.phase_iv import diagnosis, episode, rework
from research.phase_iv.audio_suite import v


class ObservationTest(TestCase):
    @skipUnless(os.environ.get('PB_IV') or shutil.which('iverilog'),'Requires Icarus')
    def test_roundtrip(self):
        prefix = Path(os.environ['PB_IV']) if os.environ.get('PB_IV') else None
        for study in ('stereo-budget','scan-budget'):
            r,d = next(iter(rework.failures(study).values()))
            record,_,_ = rework.identify(study,r,d)
            for arm,policy in diagnosis.ARMS.items():
                slot = dict(**record,trial='fixture',arm=arm,feedback=policy,
                            limits=rework.asdict(v.Limits(4,arm=='D')))
                with TemporaryDirectory() as tmp:
                    self.exercise(slot,Path(tmp),prefix)

    def exercise(self,slot,root,prefix):
        meta,files,g,review = rework.materialize(slot,root/'inputs',prefix)
        study = slot['parent_study']
        content = (rework.parent(study).c.program(g.c,'reference') if study=='stereo-budget'
                   else g.c.program('parallel'))
        actions = [('read',dict(file='spec.md')),('read',dict(file=meta['deliverable'])),
                   ('test',{}),('edit',dict(file=meta['deliverable'],content=content)),('test',{}),('submit',{})]

        def respond(i,body,timeout):
            name,args = actions[i-1]
            call = dict(index=0,id=f'call_unit_{i}',type='function',
                        function=dict(name=name,arguments=json.dumps(args)))
            message = dict(role='assistant',content='',tool_calls=[call])
            reply = dict(model='deepseek-flash',id=f'unit_{i}',
                         choices=[dict(index=0,finish_reason='tool_calls',message=message)],
                         usage=dict(prompt_tokens=30,completion_tokens=20,total_tokens=50,
                                    prompt_cache_hit_tokens=0))
            v.save(root/f'api-{i:02d}.json',dict(request=body,response=reply,started=i,ended=i+1))
            return reply

        def grade(src,dest,role):
            v.save(root/('time-'+dest.name+'.json'),dict(role=role,seconds=0))
            return g.grade(src,dest,role)

        v.save(root/'plan.json',dict(slot=slot))
        episode.run(root,meta,files,grade,slot,respond,prefix=prefix)
        v.save(root/'elapsed.json',dict(seconds=6))
        data = episode.inspect(root,meta,files,g,review,slot)
        self.assertTrue(episode.replay(data)['repair_opportunity_chain'], [(e['action'].get('tool'),e['observation'].get('reason',e['observation'].get('status')),e['observation_delivered']) for e in data['trace']])
        failure = data['trace'][2]['observation']
        self.assertEqual('public_sample' in failure,slot['arm']!='A')
        self.assertEqual('workspace' in failure,slot['arm']=='D')
        if 'public_sample' in failure:
            failure['public_sample']['index'] += 1
        else:
            failure['status'] = 'PASS'
        with self.assertRaises(ValueError):
            episode.replay(data)
