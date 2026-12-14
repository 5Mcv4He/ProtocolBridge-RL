import unittest
from pathlib import Path

from research.calibration_costs import estimate, rollup


class Costs(unittest.TestCase):
    def test_no_cpu_as_wall(self):
        out=rollup([dict(compile_attempts=1,simulation_attempts=44,
                         compile_cpu_seconds_reported=20,simulation_cpu_seconds_reported=15)])
        self.assertEqual(out['simulation_calls'],44)
        self.assertNotIn('simulation_wall_s',out)
        self.assertEqual(out['compile_cpu_s'],20)

    def test_ledger(self):
        root=Path('experiments/rollout-calibration-v1')
        costs=estimate(root,['first-six','reset','finite'])
        self.assertEqual(costs['totals']['tokens'],1127446)
        self.assertEqual(costs['eda']['simulation_calls']-costs['eda']['simulation_timed_calls'],172)
        self.assertEqual(costs['eda']['synthesis_calls'],3)
        self.assertEqual(costs['episodes']['census-b1-02']['heldout'],{})
        self.assertNotIn('reward',costs['episodes']['census-b1-03']['heldout'])
        with self.assertRaises(ValueError):
            estimate(root,['first-six','first-six'])
