from unittest import TestCase
from research.phase_iii import decision_review as evidence


class DecisionComparison(TestCase):
    def test_actual_repair_modes(self):
        result = evidence.profile()
        self.assertEqual(result['paired_change'],{0:22,-1:4,1:10})
        self.assertEqual(result['remove_one_object']['rise'],2)
        for arm,n in (('N',7),('S',6)):
            r = result[arm]
            self.assertEqual(r['outcome']['exchanged'],n)
            self.assertEqual(r['broke_other_inputs'],n+r['outcome']['mixed'])
            self.assertEqual(sum(r['outcome'].values()),36)
