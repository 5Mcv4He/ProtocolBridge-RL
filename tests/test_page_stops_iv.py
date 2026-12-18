import json
from unittest import TestCase

from research.phase_iv import budget, interrupted


class Stops(TestCase):
    def test_all_interrupted_replays(self):
        count = 0
        seen = set()
        with (budget.ROOT/'page-budget.jsonl').open() as fh:
            for line in fh:
                d = json.loads(line)
                if d['schema'] not in ('public-stop-1','truncated-call-1'):
                    continue
                count += 1
                result = interrupted.check(d,seen)
                self.assertTrue(result['interrupted'])
                self.assertFalse(result['submitted'])
                self.assertIsNone(d['audit']['reward'])
                with self.assertRaises(ValueError):
                    interrupted.check(d,seen)
                d['calls'][-1]['request'] = '0'*64
                with self.assertRaises(ValueError):
                    interrupted.check(d,set())
        self.assertEqual(count,6)
