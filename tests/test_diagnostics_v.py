from collections import Counter
import unittest

from research.phase_v import comparison,release,dispatch,preservation,suite
from research.phase_iv6.coverage import read

DATA = release.DATA/'results'


class Diagnostics(unittest.TestCase):
    def test_distinct_positions_and_missing_launch(self):
        quick = suite.roster(True)
        rows = [dict(trial=s['trial'],config=i['config'],submitted=True,reward=1,
                     provider='test',model='local') for i,s in suite.schedule(quick)]
        for bad in (rows[1:],rows+[rows[0]],[dict(rows[0],submitted=False)]+rows[1:],
                    [dict(rows[0],config='bad')]+rows[1:]):
            with self.assertRaises(ValueError):
                comparison.compare(rows,bad,quick)
        shifted = [dict(r,reward=None,submitted=False) for r in rows]
        result = comparison.compare(rows,shifted,quick)
        self.assertEqual(result['delta_per_start'],-1)
        self.assertIsNone(result['candidate']['totals']['per_binary'])

    def test_real_public_timeout(self):
        raw = list(read(DATA/'dispatch.jsonl'))
        checks = list(read(DATA/'perturbed.jsonl'))
        self.assertEqual(len(raw),4)
        self.assertEqual([r['trial'] for r in raw],[r['trial'] for r in checks])
        self.assertEqual([x['public_replay'] for x in raw],['simulation_timeout']*4)
        self.assertTrue(all(x['original_reward'] is None for x in raw+checks))
        self.assertEqual(Counter(x['public_replay'] for x in checks),
                         {'counterexample':2,'simulation_timeout':1,'pass':1})
        with self.assertRaises(ValueError):
            dispatch.perturb(raw[0]['trial'],'not the original')

    def test_replay_totals(self):
        rows = list(read(DATA/'changes.jsonl'))
        stats = preservation.metrics(rows)
        self.assertEqual((stats['pairs'],stats['removed'],stats['introduced']),(1044,429,89))
        self.assertEqual(stats['status']['incomplete_replay'],1)
        self.assertEqual(sum(stats['status'].values()),stats['population'])
        quick, = read(DATA/'quick-replay.jsonl')
        self.assertEqual(quick['delta_per_start'],0)
        self.assertEqual(quick['candidate']['totals']['starts'],80)
        self.assertEqual(quick['candidate']['totals']['submitted'],76)
        self.assertEqual(quick['candidate']['totals']['success'],44)
        self.assertEqual(quick['candidate']['totals'],quick['baseline']['totals'])

    def test_targets_are_not_independent_sources(self):
        data, = read(DATA/'sensor-pairs.jsonl')
        self.assertEqual(data['root'],release.CURRENT)
        self.assertEqual(data['eligible'],6)
        self.assertEqual(data['distinct']['behavior'],4)
        self.assertEqual(data['distinct']['joint'],1)
