from copy import deepcopy
import unittest

from research.calibration_release import ROOT, behavior, join_pool, read, release


class Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report, cls.costs, cls.table, cls.features = release(
            ROOT, 'first-six reset finite repair checkers serial restored bitfold stimulus'.split(),
            'A1 A2 A3 A3b A4 B1 D1 C1 C2 B2 B3 C3 B4'.split())

    def test_quality_hold_and_recovery(self):
        self.assertEqual(len(self.table),88)
        self.assertEqual(sum(x['new'] for x in self.table),33)
        self.assertEqual(len(self.features),32)
        self.assertEqual(self.report['states']['quality_hold'],2)
        self.assertEqual(self.report['states']['pool_open'],51)
        self.assertEqual(sum(x['null'] for x in self.table),7)
        pool = read(ROOT/'pool-v10.json')
        pool['tasks'][0]['admission_sha256'] = ''
        with self.assertRaises(ValueError):
            list(join_pool(read(ROOT/'baseline.json'),pool,self.report,self.costs))

    def test_actual_test_and_same_response(self):
        row = read(ROOT/'restored/summary.json')['rows'][0]
        original = read(ROOT/'restored/exchange/census-b3-00/training/rollouts.jsonl')
        e = behavior(row,original)
        self.assertEqual(e['changed_after'],[dict(failed=4,changed=5,rechecked=True)])
        self.assertTrue(e['feedback_before_submit'])
        changed = deepcopy(original)
        changed['model_requests'][3]['prior_tool_results'] = []
        self.assertFalse(behavior(row,changed)['changed_after'])
        changed['model_requests'][-1]['prior_tool_results'] = []
        self.assertFalse(behavior(row,changed)['feedback_before_submit'])

    def test_stimulus_shared_control_build(self):
        r = self.costs['episodes']['census-b4-00']
        self.assertEqual(r['solve_and_terminal']['compile_calls'],1)
        self.assertEqual(r['solve_and_terminal']['simulation_calls'],5)
        self.assertEqual(r['heldout']['compile_calls'],0)
        self.assertEqual(r['heldout']['simulation_calls'],2)
        self.assertNotIn('reward',r['heldout'])
        self.assertNotIn('compile_wall_s',r['solve_and_terminal'])
