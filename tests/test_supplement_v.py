from collections import Counter
from pathlib import Path
import unittest

from research.phase_iv6.coverage import read,digest
from research.phase_v import round_check,submission_audit


class PanelTests(unittest.TestCase):
    def test_locked_scope(self):
        p = Path('experiments/phase-v/deficits.jsonl')
        self.assertEqual(digest(p),'bbb84e555f6d89fd06f1b01ef146326625b5894b2ebdfcd3018298afaf3cea33')
        rows = list(read(p))
        self.assertEqual(len({r['config'] for r in rows}),107)
        self.assertEqual(len({k for r in rows for k in r['requirements']}),25)
        self.assertTrue(all(r['needed']==1 and r['completed']==2 for r in rows))
        self.assertEqual(Counter(r['scope'] for r in rows),
                         dict(open=2,material=46,finite=18,activity=29,site=12))

    def test_one_not_five(self):
        rows = round_check.first(Path('experiments/phase-v/formal'))
        self.assertEqual(Counter(r['reward'] for r in rows),{1:58,0:51,None:13})
        self.assertEqual(sum(r['submitted'] for r in rows),113)
        self.assertEqual(sum(r['requests'] for r in rows),1025)
        sample = submission_audit.first_round(rows)
        self.assertEqual(Counter(r['reward'] for r in sample),{1:27,0:17})
        with self.assertRaises(ValueError):
            submission_audit.first_round(rows[:-1]+rows[:1])
        with self.assertRaises(ValueError):
            round_check.benchmark.report(rows)

    def test_cross_tool_receipts(self):
        data = Path('experiments/phase-v')
        path = data/'formal-vcs.jsonl'
        self.assertEqual(digest(path),'c04d065c510128465d78127b713ee2e99e2d9adec529d4a6b2a3079600b74515')
        rows = list(read(path))
        self.assertEqual(len({r['delivery'] for r in rows}),44)
        self.assertEqual(len({r['family'] for r in rows}),19)
        for r in rows:
            submission_audit.verify(r,r)
