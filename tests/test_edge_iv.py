from unittest import TestCase
from research.phase_iv import edge, budget


class EdgeAudit(TestCase):
    def test_unavailable(self):
        self.assertNotIn('first_fixed',edge.compare('compile_error','invalid'))

    def test_first_removed(self):
        # Two bad bits on the first edge. Fixing one is insufficient.
        old = edge.Stream('a',2,3,0b000011,dict(edge=0))
        same = edge.Stream('b',2,3,0b000010,dict(edge=0))
        later = edge.Stream('c',2,3,0b010000,dict(edge=2))
        self.assertFalse(edge.compare(old,same)['first_fixed'])
        r = edge.compare(old,later)
        self.assertTrue(r['first_fixed'])
        self.assertEqual((r['broken'],r['corrected'],r['retained']),(1,2,3))

    def test_trial_counts(self):
        z = budget.result('scan-budget')
        self.assertEqual(z['total']['records'],112)
        self.assertEqual(z['total']['repair'],10)
        self.assertEqual([z['by_arm'][a]['candidate'] for a in ('T2','T4')],[35,34])
