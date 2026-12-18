import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_ii import intervention as env,workbench as w
from task_families.uart_spool_v1.generate import generate,TASKS


class PublicRevisions(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder=Path(temp.name)
        task=generate(TASKS[0],folder/'start')
        files={k:folder/'start'/k for k in ('spec.md','queue.sv')}
        self.s=env.start(folder,task,files,None,env.Limits(tests=2,public_compiles=3,status=True))
        self.b=w.Bench(self.s,lambda _: 'private diagnostic')

    def call(self,tool,args):
        return self.b.dispatch(dict(kind='tool_request',call_id=str(self.s.actions+1),
                               name=tool,arguments=args if isinstance(args,str)
                               else json.dumps(args)))['observation']

    def read(self):
        for f in ('queue.sv','spec.md'):
            self.call('read',dict(file=f))

    def test_closed_shapes(self):
        self.assertEqual(self.call('restore',dict(revision=0))['reason'],'read_both_first')
        self.read()
        for args in ['{"revision":1,"revision":0}',dict(revision=1),dict(revision=False),
                     dict(revision=-1),dict(revision=0,path='x')]:
            self.assertEqual(self.call('restore',args)['status'],'REJECTED')
        self.assertEqual(self.s.edits,0)
        self.assertEqual(self.s.actions,8)
        self.assertEqual(self.call('lint',{})['status'],'ENV_ERROR')
        self.assertNotIn('private diagnostic',(self.s.out/'trace.json').read_text())

    def test_restore_exact_content(self):
        self.read()
        before=self.b.editable.read_bytes()
        self.call('edit',dict(content='module q;\r\nendmodule',file='queue.sv'))
        rev=self.b.editable.read_bytes()
        self.assertIn('module q;',self.call('diff',dict(revision=0))['diff'])
        self.call('restore',dict(revision=0))
        self.assertEqual(before,self.b.editable.read_bytes())
        self.call('restore',dict(revision=3))
        self.assertEqual(rev,self.b.editable.read_bytes())
        self.assertEqual(len(self.call('history',{})['revisions']),4)
        self.call('submit',{})
        with self.assertRaises(ValueError):
            self.call('restore',dict(revision=0))

    def test_compile_reserve(self):
        self.read()
        self.b.lint=lambda _: 'INVALID'
        self.assertEqual(self.call('lint',{})['diagnostic'],'INVALID')
        self.assertEqual(self.call('lint',{})['reason'],'compile_limit')
        self.assertEqual(self.s.tests,0)
