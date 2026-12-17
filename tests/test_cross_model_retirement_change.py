import unittest

from research import cross_model_retirement_change as replay


class RetirementChangeTests(unittest.TestCase):
    def test_source_and_delivery(self):
        row = replay.read(replay.ROOT/'interruptions'/(replay.TRIAL+'.json'))
        self.assertEqual(len(replay.tested_edits(row)),2)
        with self.assertRaises(ValueError):
            replay.tested_edits(dict(row, reward=1))
        row['trace'][-1]['observation_delivered'] = True
        with self.assertRaises(ValueError):
            replay.tested_edits(row)
        row['trace'][-1]['observation_delivered'] = False
        row['trace'][-1]['observation']['source_sha256'] = replay.SOURCES[0]
        with self.assertRaises(ValueError):
            replay.tested_edits(row)

    def test_controls(self):
        record = replay.read(replay.ROOT/'retirement-change.json')
        self.assertIsNone(record['reward'])
        self.assertEqual(record['model_starts'],0)
        designs = record['results']
        self.assertEqual(tuple(designs[k]['source'] for k in ('first','second')),replay.SOURCES)
        for k in ('first','delayed','registered'):
            self.assertEqual(designs[k]['waits'],['commit=1 retired=0 reads=1']*3)
        self.assertEqual(designs['second']['waits'],['commit=1 retired=1 reads=1']*3)
        self.assertEqual(designs['early']['waits'],['early']*3)
        self.assertEqual(designs['replayed']['waits'],['unexpected_setup']*3)
