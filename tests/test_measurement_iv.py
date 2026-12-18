"""Test the new scope protocol using real simulations and scripted messages."""
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from research.phase_iv import bench, instruments as port
from research.phase_iv.audio_suite import v


class Meter(TestCase):
    @skipUnless(os.environ.get('PB_IV') or shutil.which('iverilog'),'Requires Icarus')
    def test_arms(self):
        prefix = Path(os.environ['PB_IV']) if os.environ.get('PB_IV') else None
        for label,suite in port.SUITES.items():
            slots = list(port.allocation(label))
            eligible = [s for s in slots if s['origin'] in ('expected','priority')]
            for slot in eligible[:4]:
                with TemporaryDirectory() as tmp:
                    self.exercise(suite,slot,Path(tmp),prefix)

    def exercise(self,suite,slot,root,prefix):
        meta,files,g,review = suite.materialize(slot,root/'input',prefix)
        content = suite.check.encode(g.c,'good') if suite==port.atpg_suite else g.c.program('parallel')
        name = meta['deliverable']
        actions = [('read',dict(file='spec.md')),('read',dict(file=name)),('test',{}),
                   ('edit',dict(file=name,content=content)),('test',{}),('submit',{})]
        inspect = ('read',dict(file='scope.json'))
        if slot['arm']=='C':
            actions.insert(3,inspect)
            actions.insert(5,inspect)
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
        bench.run(root,meta,files,grade,slot,respond)
        v.save(root/'elapsed.json',dict(seconds=8))
        doc = bench.inspect(root,meta,files,g,review,slot)
        self.assertTrue(bench.replay(doc)['repair_opportunity_chain'])
        delivered = port.delivered(slot,doc['trace'])
        if slot['feedback']=='category':
            self.assertFalse(delivered)
        else:
            self.assertEqual(list(delivered),[3])
            if slot['arm']=='C':
                self.assertEqual(doc['trace'][5]['observation']['status'],'REJECTED')
            delivered[3]['edge']['tamper'] = True
            with self.assertRaises(ValueError):
                bench.replay(doc)
