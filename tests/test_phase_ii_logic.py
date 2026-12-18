import json
import unittest

from research.phase_ii import logic, endpoints, rules
from research.phase_ii.study import ROOT


class SymbolicChecks(unittest.TestCase):
    def test_legal_and_negative(self):
        for name,module in [('logic',logic),('endpoints',endpoints)]:
            docs=list(map(json.loads,(ROOT/(name+'.jsonl')).read_text().splitlines()))
            data=module.validate(docs)
            self.assertGreater(data['seconds'],0)
            error=next(d for d in docs if d['status']=='counterexample')
            error['witness']=None
            with self.assertRaises(ValueError):
                module.validate(docs)

    def test_implications(self):
        group=list(rules.review())
        self.assertEqual(len(group),42)
        self.assertTrue(all(z['correct']==(z['original']==1) for z in group))
        self.assertEqual(sum(z['redundant'] for z in group),1)
        check=lambda text:rules.analyze('swd_turnaround_repair_v1',text)
        self.assertTrue(check('park |=> !oe')['wrong_trigger'])
        self.assertTrue(check('park || last |=> !line_bit')['missed'])
        self.assertTrue(check('park || last |-> !oe')['false_alarm'])
        self.assertTrue(check('park || last |=> !oe')['correct'])

    def test_coverage_vs_actual_detection(self):
        self.assertFalse(endpoints.uart([128,129,129,255,1])['triple'])
        partial=endpoints.uart([129,129,0])
        self.assertTrue(partial['triple'])
        self.assertFalse(partial['exchange'])
        self.assertTrue(all(endpoints.uart([128,128,0]).values()))
