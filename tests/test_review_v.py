from pathlib import Path
from collections import Counter
import unittest
from research.phase_v import slot_review as s
from research.phase_iv6.coverage import read,digest


class ResetAudit(unittest.TestCase):
    def test_one_reset_sample(self):
        path = s.PANEL.parent/'development/slots-round1-from040/records.jsonl'
        doc, = (row for row in read(path) if row['slot']['trial']==s.TRIAL)
        self.assertEqual(doc['terminal']['reward'],0)
        self.assertEqual(s.evidence(doc['slot'],doc['submission'])['actual_bad'],1)
        with self.assertRaises(ValueError):
            s.evidence(doc['slot'],doc['submission']+' ')

    def test_reset_counts(self):
        path = s.PANEL.parent/'reset746.jsonl'
        self.assertEqual(digest(path),'ba2812790516f1df32b2cfa8a0a677b468be9d5e08ca0329b35d2d270f046efa')
        rows = list(read(path))
        self.assertEqual(len({r['trial'] for r in rows}),468)
        self.assertEqual(Counter((r['original'],r['probe']['status']) for r in rows),
                         {(1,'pass'):284,(0,'pass'):124,(0,'counterexample'):60})
        failures = [r for r in rows if r['probe']['status']=='counterexample']
        self.assertEqual(len({r['source'] for r in failures}),60)
        self.assertEqual(len({r['family'] for r in failures}),13)

    def test_cross_tool(self):
        path = s.PANEL.parent/'replay666.jsonl'
        rows = list(read(path))
        self.assertEqual(len({r['source'] for r in rows}),45)
        self.assertEqual(Counter(r['status'] for r in rows),{'pass':24,'counterexample':21})
        for r in rows:
            self.assertEqual(s.observation(r),s.observation(r['opened']))
            self.assertEqual(r['reward'],int(r['status']=='pass'))
