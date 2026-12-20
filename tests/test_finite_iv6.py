from collections import Counter
import unittest
from research.phase_iv6 import finite


class FiniteChecks(unittest.TestCase):
    def test_coverage(self):
        cases,pairs = finite.controls()
        self.assertEqual(len(cases),24)
        checks = [r for g in pairs.values() for r in g]
        self.assertEqual(Counter(r['reward'] for r in checks),{0:24,1:24})
        self.assertEqual(sum(r['reused'] for r in checks),9)
        self.assertEqual(Counter(x['stage'] for r in checks for x in r['logs']),
                         dict(simulation=47,compile=38,formal=8,synthesis=4,
                              independent_reference=4,own_netlist=4))
        self.assertEqual(len(finite.compare(pairs)),8)

    def test_matching(self):
        cases,_ = finite.controls()
        slots = list(finite.slots(cases))
        self.assertEqual(len({s['trial'] for s in slots}),48)
        for a,b in zip(slots[:24],slots[24:][::-1],strict=True):
            self.assertEqual(dict(a,trial=b['trial']),b)
            self.assertEqual(a['limits']['tests'],4)
            self.assertFalse(a['limits']['status'])
        with self.assertRaises(ValueError):
            finite.bind(cases,dict(a,initial='0'*64))
