import unittest
from pathlib import Path

from research.calibration_map import build, calibration, plans

ROOT = Path('experiments/rollout-calibration-v1')


class CalibrationMap(unittest.TestCase):
    def test_reproduces_reviewed_snapshot(self):
        doc = build(ROOT, ['first-six'], ['A1','A2','A3','A3b'])
        self.assertEqual(doc['identities'],88)
        self.assertEqual(doc['measured_now'],6)
        self.assertEqual(doc['unreconciled'],['census-a-06'])
        r = doc['reviewed']
        self.assertEqual((r['audited'],r['valid'],r['trustworthy'],r['ones'],r['zeros'],r['nulls']),
                         (6,5,5,1,4,1))
        self.assertEqual(r['tokens'],826783)
        self.assertTrue(all(c['assessment']=='insufficient' for t in doc['tasks'].values()
                            for c in t['conditions']))

    def test_repair_is_not_an_extra_base(self):
        entries = plans(ROOT,['D1'])
        self.assertTrue(all(item['base'] != item['task'] for item in entries.values()))
        with self.assertRaises(ValueError):
            plans(ROOT,['D1','D1'])

    def test_uncertain_or_small_group_is_not_a_difficulty_label(self):
        def sample(v, submitted=True):
            return dict(grade_bound=v is not None,outcome=dict(reward=v,submitted=submitted))
        self.assertEqual(calibration([sample(1)]*4+[sample(None,False)]),'insufficient')
        self.assertEqual(calibration([sample(1)]*5+[sample(None)]),'review_grading')
        self.assertEqual(calibration([sample(0)]*5),'all_zero')
        self.assertEqual(calibration([sample(0)]*5+[sample(1)]),'mixed')
