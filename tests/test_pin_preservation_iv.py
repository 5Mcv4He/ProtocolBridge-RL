import unittest
from research.phase_iv import pin_preservation as study


class Evidence(unittest.TestCase):
    def test_count_and_membership_are_distinct(self):
        stats = study.report('pin-scope')
        self.assertEqual(stats['C']['same_stimuli'],5)
        self.assertEqual(stats['B']['expanded_detection'],2)
        self.assertEqual([sum(x[k] for x in stats.values()) for k in
                          ('followups','lost_sites','gained_and_lost','same_stimuli',
                           'expanded_detection','changed_inputs_full_before')],[310,98,57,8,2,0])
