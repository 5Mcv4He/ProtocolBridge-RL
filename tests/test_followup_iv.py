import json
import os
from pathlib import Path
import unittest

from research.phase_iv import followup as f


class Followup(unittest.TestCase):
    def check_archive(self, cohort, report, count):
        archive = json.loads((f.budget.ROOT/report).read_text())
        originals = list(f.budget.records(cohort))
        self.assertEqual(len(archive), count)
        for (row, d), x in zip(originals, archive, strict=True):
            with self.subTest(trial=row['trial']):
                for name in ('trial','submitted','task','reward','arm','origin','repair','tokens'):
                    self.assertEqual(row[name], x[name])
                self.assertEqual(x['parent'], d['slot'].get('parent_trial'))
                if x['submitted']:
                    self.assertEqual(x['last'], row['source'])
                else:
                    self.assertIsNone(x['reward'])
        return archive

    def test_line(self):
        archive = self.check_archive('pixel-line','line-followup.json',24)
        self.assertEqual(sum(x['parent'] is not None for x in archive),8)
        fixed = [x['comparison'] for x in archive if x['submitted'] and x['comparison']['first_fixed']]
        self.assertEqual((len(fixed),sum(x['broken']>0 for x in fixed)),(15,4))
        if os.getenv('PB_IV'):
            self.assertEqual(list(f.review('pixel-line',Path(os.environ['PB_IV']))),archive)

    def test_return_path(self):
        for cohort, file, count in (('page-path','path-followup.json',10),
                                    ('page-revised','revised-followup.json',16)):
            archive = self.check_archive(cohort,file,count)
            for x in archive:
                self.assertNotEqual('unavailable' in x, 'dependency_observed' in x)
                if x['reward']==1:
                    self.assertIs(x['dependency_observed'], False)
            if os.getenv('PB_IV') and os.getenv('PB_VL'):
                self.assertEqual(list(f.review(cohort,Path(os.environ['PB_IV']),
                                               Path(os.environ['PB_VL']))),archive)

    def test_retirement(self):
        from research.phase_iv import page_readback as p
        root = f.budget.ROOT
        list_of_checks = json.loads((root/'page-readback.json').read_text())
        self.assertEqual(p.check(list_of_checks),21)
        escaped = {r['trial'] for r in list_of_checks if r['reward']==0 and r['outcome']=='pass'}
        self.assertEqual(escaped,{'page-path-1-B','page-path-4-B'})
        runs = json.loads((root/'page-handoff.json').read_text())
        self.assertEqual({(r['trial'],r['ack'],r['implementation']) for r in runs},
                         {(t,a,k) for t in escaped for a in (None,254,255)
                          for k in ('linear','parallel','submitted')})
        for r in runs:
            if r['implementation']=='submitted' and r['ack']==255:
                self.assertEqual((r['status'],r['first']),('counterexample',512))
            else:
                self.assertEqual((r['status'],r['first']),('pass',None))
        if os.getenv('PB_IV'):
            self.assertEqual(list(p.diagnose(Path(os.environ['PB_IV']))),runs)
