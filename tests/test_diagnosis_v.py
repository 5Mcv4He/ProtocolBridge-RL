from collections import Counter
from itertools import product
from pathlib import Path
import unittest

from research.phase_v import ack_review,diagnosis as d
from research.phase_iv6.coverage import read


class DiagnosticTests(unittest.TestCase):
    def test_population(self):
        jobs = list(d.design.objects())
        self.assertEqual(len(jobs),15)
        self.assertEqual(len(list(d.design.proposals())),24)
        self.assertEqual(len({d.design.language(j)['tree'] for j in jobs}),15)
        self.assertEqual(Counter(j.goal for j in jobs),{'expose':4,'singles':5,'combined':6})
        for j in jobs:
            self.assertNotEqual(j.source('first'),j.source('last'))
            for k in ('first','last','extend','silent'):
                xyz = d.design.parse(j,j.source(k).encode())
                self.assertEqual(d.design.complete(j,xyz),k in d.design.LEGAL)
            with self.assertRaises(ValueError):
                d.design.parse(j,j.source('discover').encode())
            with self.assertRaises(ValueError):
                d.design.parse(j,b'[[true,1,1],[1,0,0]]')

    def test_short_language(self):
        for j in d.design.objects():
            ref = d.design.language(j)
            if ref['length']<=4:
                for n in range(ref['length']+1):
                    count = sum(d.design.complete(j,w) for w in product(d.design.ACTIONS,repeat=n))
                    self.assertEqual(count,ref['accepted'] if n==ref['length'] else 0)

    def test_reproduction(self):
        path = Path('experiments/phase-v/development/supervisors-round1-from028/records.jsonl')
        doc, = [r for r in read(path) if r['slot']['trial']==ack_review.TRIAL]
        w = ack_review.evidence(doc['slot'],doc['submission'])
        self.assertEqual((w['actual_irq'],w['expected_irq']),(0,1))
        with self.assertRaises(ValueError):
            ack_review.evidence(doc['slot'],doc['submission']+' ')

    def test_published_tasks(self):
        from research.phase_v.diagnosis_entry import DIAGNOSIS
        root = Path('experiments/phase-v')
        d.audit(root/'diagnosis-open.jsonl',root/'diagnosis-vcs.jsonl')
        self.assertEqual(list(read(root/'diagnosis-map.jsonl')),[r for j,r in d.design.partition()])
        rows = list(DIAGNOSIS.catalog())
        self.assertEqual(len({i['config'] for i,s,j in rows}),30)
        self.assertEqual(Counter(i['activity'] for i,s,j in rows),
                         {'defect_detection':8,'fault_isolation':22})
