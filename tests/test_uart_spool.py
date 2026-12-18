import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from task_families.uart_spool_v1 import campaign as cp, evidence, industrial
from task_families.uart_spool_v1.generate import TASKS, Spool, HEADER, policy, controls, generate
from task_families.uart_spool_v1.oracle import model, schedule


class TestSpool(unittest.TestCase):
    def test_complete_comparison(self):
        for report in evidence.verify().values():
            self.assertEqual([report[k]['runs'] for k in ('per_schedule','once')],[24,24])
            self.assertEqual([report[k]['compiles'] for k in ('per_schedule','once')],[24,12])

    def test_domain(self):
        for args in [(True,'8n1','oldest'),(0,'8n1','newest'),(2,'7e1','newest'),(3,'8e1','middle')]:
            with self.assertRaises(ValueError):
                Spool(*args)
        for c in TASKS:
            self.assertEqual(len(set(dict(controls(c)).values())),10)
            with TemporaryDirectory() as d:
                work=Path(d)/'start'
                self.assertEqual(generate(c,work)['task_id'],c.key)
                self.assertEqual({x.name for x in work.iterdir()},{'queue.sv','spec.md'})
                self.assertFalse(policy((work/'queue.sv').read_text()))
            self.assertFalse(policy(HEADER+' /* monitor # */ endmodule'))
            for code in ('initial $finish;', 'wire a=monitor.ready;', 'always #1 a=0;', 'uart_tx t();'):
                self.assertTrue(policy(HEADER+'\n'+code+'\nendmodule'))

    def test_distinct_overflow_interaction(self):
        for overflow,head in [('oldest',0x36),('newest',0x35)]:
            c=Spool(2,'8n1',overflow)
            rows=list(model(c,schedule(c,931)))
            # Second burst stalls until ready, then pops and pushes at capacity.
            self.assertIn((1,1,0,1,1,1,head,0),[r[:4]+r[5:9] for r in rows])
            self.assertIn((0,0,0,1,0,1),[r[0:3]+r[6:7]+r[8:] for r in rows])
            with self.assertRaises(ValueError):
                list(model(c,[(0,0,0,0,0)]))

    def test_invalid_replay_and_role_boundaries(self):
        class Fake:
            cfg=dict(eda_env_script='',environment_entry_sha256='')
        with self.assertRaises(ValueError):
            industrial.freeze(Fake(),{'vectors':['a']},True,'terminal')
        with self.assertRaises(ValueError):
            industrial.Grader(TASKS[0],None,dict(public=3,terminal=4,heldout=3))
        g=object.__new__(industrial.Grader)
        g.c=TASKS[0]
        g.seeds={'terminal':2}
        with TemporaryDirectory() as d:
            out=Path(d)/'grade'
            src=Path(d)/'queue.sv'
            src.write_text('bad')
            r=g.grade(src,out,'terminal')
            self.assertIsNone(r['reward'])
            self.assertEqual(g.replay(out,'terminal',r['source_sha256']),r)
            (out/'dut.sv').write_text('changed')
            with self.assertRaises(ValueError):
                g.replay(out,'terminal',r['source_sha256'])

    def test_stale_build(self):
        rec=json.loads((evidence.ROOT/'vcs.jsonl').read_text().splitlines()[0])
        rec['runs'][1]['binary']=rec['builds'][0]['binary']
        with self.assertRaises(ValueError):
            cp.validate(TASKS[0],'reference',rec)
