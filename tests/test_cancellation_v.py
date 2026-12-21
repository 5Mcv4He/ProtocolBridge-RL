from collections import Counter
from pathlib import Path
import unittest

from research.phase_iv6.coverage import read,digest
from research.phase_v import cancellation as c,posted_review as review
from research.phase_ii.audit import fingerprint


class CancellationTests(unittest.TestCase):
    root = Path('experiments/phase-v')

    def test_exposure(self):
        p = self.root/'recheck27.jsonl'
        self.assertEqual(digest(p),'2dd02455daadb79a2bcbe81a42efb698d44d70b03dd9533547955965156420a8')
        group = list(read(p))
        self.assertEqual((len(group),len({r['trial'] for r in group})),(758,758))
        self.assertEqual(Counter((r['reward'],r['status']) for r in group),
                         {(1,'pass'):435,(0,'counterexample'):322,(0,'pass'):1})
        self.assertEqual([r['trial'] for r in group if not r['reward'] and r['status']=='pass'],
                         ['supervisors-round1-039'])

    def test_source_matched_challenge(self):
        path = self.root/'cancel27.jsonl'
        self.assertEqual(digest(path),'df0e5cb1c36a00b56f75b2552f5753f87ca1ac8e77893ffdd48c14aa21c5e2c4')
        controls = iter(read(path))
        n = 0
        for b,p,m in c.jobs():
            n += 1
            for label in (*b.engine.design.LEGAL,'missed_cancel'):
                r = next(controls)
                self.assertEqual((p.name,label,m[2]),(r['task'],r['control'],r['length']))
                self.assertEqual((fingerprint(m[0]),fingerprint(m[1])),(r['bench'],r['vectors']))
                if label=='missed_cancel':
                    self.assertEqual(r['status'],'counterexample')
                    self.assertFalse(set(r['actual'])-{'1','0'})
                else:
                    self.assertEqual(r['status'],'pass')
                    self.assertEqual(r['source'],fingerprint(p.source(label)))
        self.assertEqual(n,124)
        self.assertIsNone(next(controls,None))

    def test_wrong_delivery_rejected(self):
        with self.assertRaises(ValueError):
            review.evidence({},'changed')

    def test_binding(self):
        path = self.root/'development/reset-round2-from024/records.jsonl'
        d, = [r for r in read(path) if r['slot']['trial']==review.TRIAL]
        slot,source = d['slot'],d['submission']
        self.assertEqual(review.evidence(slot,source)['actual_bad'],1)
        self.assertEqual(d['audit']['reward'],0)
        for item,text in [(dict(slot,initial='a'*64),source),(slot,source+'\n')]:
            with self.assertRaises(ValueError):
                review.evidence(item,text)
