import json
import unittest

from research.phase_iii import witness as w, pin_report, witness_controls, witness_study as study
from research.phase_iii import lin


class Derived(unittest.TestCase):
    def test_source_and_control(self):
        self.assertEqual(witness_controls.check(),292)
        pool = list(w.catalog())
        self.assertEqual(len({c.origin for c in pool}),14)
        self.assertEqual(len(pool),40)
        self.assertEqual([c.goal for c in pool if c.origin=='cell-0-1'],['miss'])
        for c in pool:
            for _,s,r in w.controls(c):
                self.assertEqual(study.verdict(c,s),r)
            for raw in (b'[]',b'1',b'[false]',b'["-------"]',b'["0001000"]',
                        b'1'*129,b'\x80',b'["0000000",{}]'):
                self.assertIsNone(c.parse(raw))
                self.assertIn('rule',pin_report.report(c,raw,True))
            probe = pin_report.report(c,c.input(False).encode(),True)
            self.assertEqual(set(probe),{'observed'})
            self.assertTrue(all(set(k)=={'pins','matching_terms','output'} for k in probe['observed']))
            self.assertIsNone(pin_report.report(c,c.input(False).encode(),False))

    def test_full_study(self):
        rows = list(study.audit(w.receiver.ROOT/'witnesses'))
        summary = study.study(rows)
        self.assertEqual(sum(bool(r['policies']) for r in rows),26)
        self.assertEqual([summary[k]['success'] for k in
                          ('miss','extra','both','breadth','parent_cost','rare','shuffle')],
                         [4,5,0,4,3,1,2])
        self.assertEqual([summary['all'][k] for k in
                          ('n','success','submitted','valid','tokens','repair_opportunity_chain')],
                         [40,9,39,22,819163,4])


class Lin(unittest.TestCase):
    def test_record(self):
        d = w.v.read(w.receiver.ROOT/'lin.json')
        self.assertEqual(w.v.sha(w.Path(lin.__file__)),d['source'])
        self.assertEqual(d['lengths'],list(range(1,9)))
        self.assertEqual(d['master_rows'],2*d['frames'])
        self.assertEqual(list(d['post_capture_challenges'].values()),[8]*3)

    def test_three_nodes(self):
        # Separate example with a carry in the enhanced checksum.
        idle = (1,1,1)
        def byte(driver,b):
            return [tuple(0 if j==driver and not bit else 1 for j in range(3))
                    for bit in [0]+[(b>>i)&1 for i in range(8)]+[1]
                    for _ in range(16)]
        self.assertEqual(lin.protected(0),128)
        header = [(0,1,1)]*208+[idle]*16+byte(0,85)+byte(0,128)
        for p in (0,1,2):
            frame = header+byte(p,255)+byte(p,127)
            self.assertEqual(lin.decode(frame),[lin.Frame(0,p,b'\xff',127)])
            self.assertRaisesRegex(ValueError,'Checksum',lin.decode,frame[:-160]+byte(p,128))
            self.assertRaisesRegex(ValueError,'Wrong driver',lin.decode,frame[:-160]+byte((p+1)%3,127))
            self.assertRaisesRegex(ValueError,'short word',lin.decode,frame[:-1])
            self.assertEqual(lin.decode(frame[:-7],stop_at_sample=True),lin.decode(frame))
            self.assertRaisesRegex(ValueError,'short word',lin.decode,frame[:-8],stop_at_sample=True)
        self.assertRaisesRegex(ValueError,'PID parity',lin.decode,
                               header[:-160]+byte(0,64)+byte(1,255)+byte(1,127))
        self.assertRaisesRegex(ValueError,'Empty',lin.decode,[idle])
        self.assertRaisesRegex(ValueError,'overlap',lin.decode,[(0,0,1)])
