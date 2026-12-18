from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase

from research.phase_iv import audio_suite as a, audio_delta as delta, audio_gate as gate


class Stereo(TestCase):
    def test_qualification(self):
        report = a.v.read(gate.ROOT/'stereo.json')
        self.assertEqual([z['runs'] for z in gate.audit(report)],[252,26])
        report['open'][0]['source'] = 'e'*64
        with self.assertRaises(ValueError):
            list(gate.audit(report))

    def test_state(self):
        starts = list(a.allocation())
        self.assertEqual(len({r['condition'] for r in starts}),60)
        for p in a.c.ports():
            for k in a.c.LEGAL:
                self.assertEqual(delta.behavior(a.c.program(p,k)),delta.goal(p))
            for role in gate.ROLES:
                rows,_ = a.check.table(p,role)
                for pins,_,outputs,_ in rows:
                    self.assertEqual(a.check.isolated(p,pins),outputs)
        results = delta.collisions()
        self.assertTrue(all(r['single_only']>0 for r in results))
        self.assertEqual(sum(r['combined_only']>0 for r in results),4)

    def test_tamper(self):
        s = next(a.allocation())
        with TemporaryDirectory() as tmp:
            _,files,_,_ = a.materialize(s,Path(tmp))
            files['policy.sv'].write_text('changed')
            with self.assertRaises(ValueError):
                a.materialize(s,Path(tmp))
        with self.assertRaises(a.check.logic.Invalid):
            a.check.parse(b'assign write_word = 1\'b1; $finish;')
        p = next(a.c.ports())
        src = a.c.program(p,'reference')
        self.assertNotEqual(src,src.replace('^ saved','^~saved'))
        self.assertIsNone(delta.behavior(src.replace('^ saved','^~saved')))

    def test_metamer(self):
        p = next(a.c.ports())
        before = a.c.program(p,'reference')
        after = before.replace('(ws ^','(prev_ws ^')
        trees = a.check.parse(after.encode())
        self.assertEqual(a.check.first_error(p,'terminal',trees)['check'],'isolated')
        row = delta.delta(p,before,after)
        self.assertEqual(row['corrected'],0)
        self.assertGreater(row['broken'],0)
