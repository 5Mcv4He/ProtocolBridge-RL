import unittest
from copy import deepcopy

from research.phase_iv6 import field_stop, retirement
from research.phase_iv6.coverage import ROOT, read


class RetirementTests(unittest.TestCase):
    def test_enrollment(self):
        cases = retirement.cases()
        order = list(retirement.batches(cases))
        self.assertEqual(len(cases),13)
        self.assertEqual(len(order),26)
        starts = [s[0] for _,s in order]
        self.assertEqual(len({s['trial'] for s in starts}),26)
        self.assertEqual([s['condition'] for s in starts[:13]],
                         [s['condition'] for s in starts[13:][::-1]])
        self.assertEqual(sum(s['limits']['tests']==2 for s in starts),4)
        self.assertTrue(all(s['limits']['actions']==20 for s in starts))

    def test_stop(self):
        root = ROOT/'retirement'
        doc, = read(root/'interruption.jsonl')
        _,slots = list(retirement.batches(retirement.cases()))[4]
        item = dict(file='bridge.sv')
        seen = set()
        replacement,(r,_) = field_stop.split(root,[(item,slots[0])],seen)
        self.assertEqual(len(seen),5)
        self.assertEqual(r['tokens'],29491)
        self.assertFalse(r['submitted'] or r['reviewed'])
        self.assertIsNone(r['reward'])
        self.assertNotEqual(replacement[0][1]['trial'],r['trial'])
        self.assertTrue(field_stop.site_job(root)['delivered'])
        with self.assertRaises(ValueError):
            field_stop.replay(doc,slots[0],item,seen)
        altered = deepcopy(doc)
        altered['trace'][-1]['observation_delivered'] = True
        with self.assertRaises(ValueError):
            field_stop.replay(altered,slots[0],item,set())
