import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from research.phase_ii import pinpoint as pp
from task_families.uart_spool_v1.generate import TASKS,generate,source


class PinIsolation(unittest.TestCase):
    def setUp(self):
        self.raw=dict(category='transition_mismatch',source_sha256=pp.START,reward=0,
            evaluation_role='public',first_difference=dict(check='valid',index=5,
            expected='0',actual='1',status='counterexample',extra='not visible'))

    def test_failure_boundary(self):
        output=pp.difference(self.raw,pp.START)
        self.assertEqual(output,dict(check='valid',index=5,expected='0',actual='1'))
        for changes in [dict(evaluation_role='terminal'),dict(evaluation_role='heldout'),
                        dict(source_sha256='other'),dict(reward=1)]:
            with self.assertRaises(ValueError):
                pp.difference(dict(self.raw,**changes),pp.START)
        for changes in [dict(index=True),dict(index=-1),dict(index=3944),dict(check='other'),
                        dict(actual='metadata'),dict(actual='0')]:
            raw=dict(self.raw,first_difference=dict(self.raw['first_difference'],**changes))
            with self.assertRaises(ValueError):
                pp.difference(raw,pp.START)

    def test_controller_delivery(self):
        v=pp.v
        for signal in (False,True):
            with TemporaryDirectory() as name:
                root=Path(name)
                meta=generate(TASKS[0],root/'start')
                meta['profile']='finite'
                files={n:root/'start'/n for n in ('queue.sv','spec.md')}
                starter=source(TASKS[0],'flush')
                files['queue.sv'].write_text(starter)
                def grade(file,dest,role):
                    self.assertEqual(role,'public')
                    return dict(self.raw,source_sha256=v.sha(file))
                s=v.start(root,meta,files,grade,v.arm(4,'A'))
                pp.attach(s,signal)
                def send(i,body,timeout):
                    if i==2:
                        seen=json.loads(body['messages'][-1]['content'])
                        self.assertEqual('first_difference' in seen,signal)
                        self.assertNotIn('not visible',str(seen))
                    msg=dict(role='assistant',content='')
                    if i==1:
                        msg['tool_calls']=[dict(type='function',id='test-1',
                                                function=dict(name='test',arguments='{}'))]
                    choice=dict(finish_reason='tool_calls' if i==1 else 'stop',message=msg)
                    return dict(id=str(i),model='fixture',choices=[choice],usage=dict(
                                prompt_tokens=1,completion_tokens=1,total_tokens=2))
                self.assertEqual(v.solve(s,send),'stop')
                self.assertTrue(s.trace[0]['observation_delivered'])
                self.assertEqual(s.tests,1)
                self.assertFalse(s.submitted)
