import unittest
from research import cross_model_subset_review as study


class SubsetReviewTests(unittest.TestCase):
    def test_frozen_outcomes(self):
        evidence = study.read(study.ROOT/'subset-review.json')
        self.assertEqual(study.report(study.ROOT), {k:v for k,v in evidence.items() if k!='local_replay'})
        self.assertEqual((evidence['minimum'],evidence['minimum_masks'],evidence['sufficient_masks']), (10,3,88))
        left = evidence['arms']['deepseek']['events'][-1]
        self.assertTrue(left['same_rows_as_start'])
        self.assertEqual((left['distinct'],left['reachable_minima']), (5,3))
        right = evidence['arms']['qwen']['events']
        self.assertEqual([e['distinct'] for e in right], [3,3,3,3,4])
        self.assertTrue(all(not e['reachable_sufficient'] for e in right))
        self.assertEqual(right[-1]['offline_single_row_restorations'],
                         [dict(after_rows=5,op=4,reachable_minima=3)])

    def test_multiplicity_order_and_empty(self):
        a, b = [1,1,0], [4,0,0]
        for seq in ([],[a,a],[b,a]):
            with self.assertRaises(ValueError):
                study.reach([a,b], seq, [[a]])
        self.assertEqual(study.reach([a,b,a], [a,a], [[a,b],[a,a]]),1)

    def test_no_restoration_by_inventing_rows(self):
        a, b = [1,1,0], [4,0,0]
        self.assertEqual(study.reinstatements([a,b], [b], [[b,a]]),[])
        self.assertEqual(study.reinstatements([a,b], [b], [[a,b]]),
                         [dict(after_rows=0,op=1,reachable_minima=1)])
