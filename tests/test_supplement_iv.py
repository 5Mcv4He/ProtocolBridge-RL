import json
import unittest
from collections import Counter
from research.phase_iv import supplement as s


class Extension(unittest.TestCase):
    def test_unique_calls_and_coverage(self):
        z = s.v.read(s.ROOT/'coverage.json')
        counts, ids, trials = Counter(), set(), set()
        for name, digest in [('coverage.jsonl',z['sha256']),
                             ('coverage-finish.json',z['separate_recovery']['sha256'])]:
            f = s.ROOT/name
            self.assertEqual(s.v.sha(f),digest)
            with f.open() as src:
                for d in (map(json.loads,src) if name.endswith('jsonl') else [json.load(src)]):
                    trial = d['slot']['trial']
                    self.assertNotIn(trial,trials)
                    trials.add(trial)
                    for c in d['calls']:
                        r = c['response']
                        self.assertNotIn(r['id'],ids)
                        ids.add(r['id'])
                        counts['tokens'] += r['usage']['total_tokens']
                    counts[d['terminal']['reward']] += 1
        self.assertEqual((len(trials),len(ids),counts['tokens']),(307,3123,16767244))
        self.assertEqual((counts[1],counts[0],counts[None]),(124,153,30))
        self.assertEqual(z['current']['ever_judged'],1442)
