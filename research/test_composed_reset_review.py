import unittest
from pathlib import Path

from environment.task_pool_v10 import REVIEW, restrict
from research.calibration_map import build
from research.composed_reset_review import missing_response_bins
from research.trajectory_uses import sha
from research.evaluation_inventory import read

ROOT = Path('experiments/rollout-calibration-v1')


class ResetReview(unittest.TestCase):
    def test_hold_and_counts(self):
        hold = read(REVIEW)
        self.assertEqual(sha(hold['evidence']),hold['evidence_sha256'])
        pool = read(ROOT/'pool-v10.json')
        self.assertEqual((pool['source_matched_count'],pool['count'],len(pool['withheld'])),(53,51,2))
        self.assertFalse(any(t['runner']==hold['runner'] for t in pool['tasks']))
        trial = dict(task_id='future',runner=hold['runner'])
        previous = dict(source_matched_count=3,tasks=[trial,dict(runner='unrelated')],withheld=[dict(task_id='old')])
        updated = restrict(previous,hold)
        self.assertEqual([t['task_id'] for t in updated['withheld']],['old','future'])
        self.assertEqual(updated['tasks'],[dict(runner='unrelated')])
        self.assertEqual(len(previous['tasks']),2)
        with self.assertRaises(ValueError):
            restrict(previous,dict(hold,domain='different'))

    def test_no_successful_grade_for_missing_bins(self):
        report=read(ROOT/'reset-review.json')
        self.assertFalse(report['training_exported'])
        self.assertIsNone(report['raw_reward'])
        self.assertEqual(len(report['witnesses']),6)
        with self.assertRaises(ValueError):
            missing_response_bins(dict(reward=1,functional_cross=report["coverage"]))
        m=build(ROOT,['first-six','reset'],['A1','A2','A3','A3b','A4'])
        self.assertEqual(m['actual'],8)
        self.assertEqual(m['tokens_including_research_only'],1083480)
        self.assertEqual(m['reviewed']['audited'],7)
        self.assertEqual(m['tasks'][report['task_id']]['raw_nulls'],1)
        self.assertEqual(m['unreconciled'],[])
