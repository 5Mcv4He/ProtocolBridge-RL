from unittest import TestCase

from research.phase_v import gap_delta


class GapDelta(TestCase):
    def test_full_scope(self):
        data = list(gap_delta.rows())
        result = gap_delta.summarize(data)
        self.assertEqual(result['matched_trials'],108)
        self.assertEqual(len({r['id'] for r in data}),91)
        self.assertEqual(sum(result['original'].values()),179)
        for k,n in [('frozen',76),('receivers',82),('with_assertions',84)]:
            self.assertEqual(sum(result[k]['cleared'].values()),n)
        latest = result['with_assertions']
        self.assertEqual((latest['all_original_cleared'],latest['no_flags']),(45,3))
        self.assertEqual(latest['newly_flagged']['repetition_gap'],1)
        self.assertEqual(latest['persistent']['repetition_gap'],0)
        self.assertEqual(latest['remaining']['no_second_confirmed_group'],83)
        self.assertEqual(sum(latest['newly_flagged'].values()),123)

    def test_no_silent_reclassification(self):
        for flags in (['build_or_qualify'],['other'],['repetition_gap']*2):
            with self.assertRaises(ValueError):
                gap_delta.flags(flags)
