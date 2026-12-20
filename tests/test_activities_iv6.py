import unittest
from research.phase_iv6 import activities


class IndustrialPairs(unittest.TestCase):
    def test_new_controls(self):
        pairs = activities.controls()
        self.assertEqual(len(pairs),60)
        for group in pairs.values():
            x = group[1]
            with self.assertRaises(ValueError):
                activities.audit(dict(x,observed=dict(x['observed'],verification_complete=False)))
            if x['observed']['schema']=='serial-property-v1':
                with self.assertRaises(ValueError):
                    activities.audit(dict(x,observed=dict(x['observed'],actual_hits=0)))
            elif 'compile_exit' in x['observed']:
                with self.assertRaises(ValueError):
                    activities.audit(dict(x,observed=dict(x['observed'],compile_exit=1)))
