import json
import unittest

from research.phase_iv6 import allowance
from research.phase_iv6.coverage import ROOT, digest, read


class PublicTestIntervention(unittest.TestCase):
    def test_original_plan_and_counts(self):
        path = ROOT/'allowance'
        self.assertEqual(digest(path/'plan.jsonl'),allowance.PLAN)
        self.assertEqual(digest(path/'index.jsonl'),'6f46d1b631ebd4331204fea2c0a9f58eee6a248ad88991a4d2c4c21afd8a17d9')
        plan = list(read(path/'plan.jsonl'))
        docs = []
        for item in read(path/'index.jsonl'):
            group = path/item['batch']
            self.assertEqual(digest(group/'seal.json'),item['seal'])
            seal = json.loads((group/'seal.json').read_text())
            self.assertEqual(digest(group/'records.jsonl'),seal['evidence'])
            docs.extend(read(group/'records.jsonl'))
        self.assertEqual([d['slot'] for d in docs],[x['slot'] for x in plan])
        self.assertEqual(len({s['slot']['trial'] for s in plan}),45)
        for t,submitted,correct in [(2,14,2),(4,10,2),(6,11,4)]:
            arm = [d for d in docs if d['slot']['limits']['tests']==t]
            self.assertEqual(len(arm),15)
            self.assertEqual(sum(d['audit']['submitted'] for d in arm),submitted)
            self.assertEqual(sum(d['audit']['reward']==1 for d in arm),correct)
        with self.assertRaises(ValueError):
            allowance.contrasts([dict(parent_config=str(i%5),trial='same') for i in range(45)])
