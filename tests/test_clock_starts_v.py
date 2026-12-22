from itertools import permutations
import unittest

from research.phase_v import clock_starts as starts


def panel():
    # Two successes on each side, but only the second wave overlaps.
    for arm in starts.STARTS:
        for side, wins in enumerate(((1, 2), (2, 3))):
            for wave in range(1, 4):
                reward = 1 if wave in wins else None
                yield dict(trial=f'{arm}-{wave}-{side}', group='g', problem=side, origin=arm,
                           initial='starter', wave=wave, tokens=10, parent_trial=None, submitted=bool(reward),
                           current_reward=reward, reward=reward)


class HistoricalArms(unittest.TestCase):
    def test_min_max_all_orderings(self):
        rows = list(panel())
        stats = starts.summarize(rows)
        for arm in starts.STARTS:
            a = stats['arms'][arm]
            self.assertEqual((a['starts'], a['binary'], a['paired'], a['both_always']), (6, 4, 1, 0))
            self.assertEqual((a['paired_min'], a['paired_max']), (1, 2))
        for i in range(4):
            for j in range(4):
                for r in rows:
                    r['current_reward'] = int(r['wave'] <= (i,j)[r['problem']])
                a = starts.summarize(rows)['arms']['design']
                counts = [sum(k<j for k in order[:i]) for order in permutations(range(3))]
                self.assertEqual((a['paired_min'], a['paired_max']), (min(counts), max(counts)))

    def test_no_replacement(self):
        rows = list(panel())
        for broken in (rows[:-1], rows + [rows[0]], rows[:-1] + [rows[0]]):
            with self.assertRaises(ValueError):
                starts.summarize(broken)
        rows[0]['initial'] = 'other'
        with self.assertRaises(ValueError):
            starts.summarize(rows)

    def test_same_starter_and_changed_rule(self):
        rows = list(panel())
        for r in rows:
            if r['origin']=='compound' and r['problem']==1:
                r.update(initial='revealing', current_reward=0)
        s = starts.summarize(rows)
        self.assertEqual(s['arms']['compound']['same_starter'], 0)
        self.assertEqual(s['arms']['shared_error']['same_starter'], 1)
        self.assertEqual(s['changes']['compound_shared_error']['more'], 1)
        self.assertEqual(s['changes']['compound_shared_error']['same'], 1)
