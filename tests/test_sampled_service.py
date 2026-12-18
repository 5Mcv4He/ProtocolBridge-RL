from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import json

from research.phase_iii import sideband as sb
from task_families.sampled_service import verify as v


class ServiceJoin(TestCase):
    def test_composition(self):
        for c in v.cat.family():
            bad = v.challenge(c)
            self.assertTrue(bad['management'])
            self.assertTrue(all(i%8==6 for i in bad['fast_assumed']))
            self.assertTrue(all(i%8==4 for i in bad['late_only']))
            self.assertEqual(c.spec().count(' '.join(c.inputs)),1)
        slots = list(sb.allocation())
        self.assertEqual(len(slots),54)
        self.assertEqual(len({s['condition'] for s in slots}),18)

    def test_read_path_via_controller(self):
        slot = next(s for s in sb.allocation() if s['arm']=='P')
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            meta,files,g,replay = sb.materialize(slot,root/'start')
            trial = sb.v.start(root,meta,files,None,sb.v.Limits(4,False))
            sb.attach(trial,slot)

            def script(i,body,timeout):
                if i==2:
                    return dict(model='unit',id='end',usage=usage,
                                choices=[dict(message=dict(role='assistant'),finish_reason='stop')])
                self.assertIn('probe:',sb.request(body)['tools'][0]['function']['description'])
                batch = [dict(type='function',id=f'c{j}',function=dict(name='read',
                          arguments=json.dumps({'file':name})))
                         for j,name in enumerate(['spec.md','policy.sv','probe:drain,valid',
                                    'probe:../hidden','probe:valid,valid','probe:','probe:slow'])]
                return dict(model='unit',id='test',usage=usage,
                            choices=[dict(message=dict(role='assistant',tool_calls=batch),
                                          finish_reason='tool_calls')])
            usage = dict(prompt_tokens=1,completion_tokens=1,total_tokens=2)
            self.assertEqual(sb.v.solve(trial,script),'stop')
            self.assertEqual((trial.tests,trial.actions),(0,7))
            z = [e['observation'] for e in trial.trace]
            self.assertEqual(z[2]['content']['observed']['remove'],1)
            self.assertEqual(set(z[2]['content']),{'inputs','observed','source_sha256'})
            self.assertEqual(z[3]['status'],z[4]['status'])
            self.assertEqual(z[3]['status'],'REJECTED')
            self.assertEqual(z[6]['reason'],'probe_budget_exhausted')
