"""Offline invariants of the evaluation inventory, independent of private archives."""
import unittest

from research.evaluation_inventory import assemble, counts, legacy, observation, read


class Census(unittest.TestCase):
    def test_registry(self):
        history = list(legacy())
        self.assertEqual(len(history), 35)
        self.assertEqual(len({x['task_id'] for x in history}), 35)
        self.assertEqual(len({x['base_task_id'] for x in history}), 33)

    def test_no_inferred_observation(self):
        item = dict(task_id='a', group='example')
        doc = assemble({'a':item}, [])
        self.assertEqual(doc['historical_identities_with_records'], 0)
        self.assertEqual(item['historical']['records'], 0)
        with self.assertRaises(ValueError):
            assemble({'a':item}, [{'task_id':'orphan'}])

    def test_repair_keeps_own_condition(self):
        r = dict(schema='test', task_id='repair', base_task_id='a', episode_id='x',
                 resources={}, versions={'admission_sha256':'h'},
                 outcome=dict(reward=None, category='agent_incomplete', submitted=False))
        row = observation(r,'manifest')
        item = dict(group='pool',admission_sha256='h')
        assemble({'a':item},[row])
        self.assertEqual(row['condition_task'], 'repair')
        self.assertEqual(item['historical_exact_admission_links'], 0)
        self.assertIsNone(row['tokens'])
        self.assertEqual(counts([row])['zero'], 0)
        self.assertEqual(counts([row])['null'], 1)

    def test_snapshot_consistency(self):
        data = read('experiments/rollout-calibration-v1/baseline.json')
        observations = data['historical_observations']
        self.assertEqual(len({r['episode_id'] for r in observations}), len(observations))
        self.assertEqual(data['history'], counts(observations))
        self.assertEqual(len({r['task_id'] for r in observations}), data['historical_identities_with_records'])
        self.assertEqual(data['history']['records'], sum(t['historical']['records'] for t in data['tasks']))
        for t in data['tasks']:
            self.assertEqual(t['historical'], counts([r for r in observations if r['task_id']==t['task_id']]))
