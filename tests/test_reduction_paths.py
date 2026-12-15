from unittest import TestCase
from research.reduction_paths_v4 import graph


class DeletionPaths(TestCase):
    def test_bridge(self):
        # From 1111 there is a path to 1 via 111 and 11. From 1101
        # one must skip two rows together. From 1110 even that is impossible.
        r = graph([[0],[1],[2],[3]],{15,14,13,7,3,1})
        self.assertTrue(r['optimal_path_from_original'])
        self.assertEqual(r['sufficient_first_deletions'],[1,2,4])
        self.assertEqual(r['can_skip_to_optimum_but_not_by_sufficient_steps'],1)
        self.assertEqual(r['missing_all_original_optima'],1)
        self.assertEqual(r['first_stranded_files'],2)
        self.assertEqual(r['example_dead_end'],[1,3,4])

    def test_duplicates(self):
        r = graph([[1],[1]],{1,2,3})
        self.assertEqual(r['optimal_sequences'],1)
        self.assertEqual(r['optimal_masks'],2)
        self.assertEqual(r['first_distinct_files'],1)
        self.assertEqual(r['reachable_nonoptimal_dead_ends'],0)
        for invalid in [{0,1},{1},{3,5}]:
            with self.assertRaises(ValueError):
                graph([[1],[1]],invalid)
