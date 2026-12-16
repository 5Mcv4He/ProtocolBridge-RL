import unittest
from collections import Counter
from research import cross_model_yield as report
from research.cross_model_checkpoint import HOME,read,sha
from research import cross_model_trim_lab as lab
from pathlib import Path


class Yield(unittest.TestCase):
    def test_complete(self):
        data=read(report.BASE/'yield-0022.json')
        totals=data['groups']['primary']['counts']
        self.assertEqual((totals['starts'],totals['binary'],totals['pass'],totals['distinct_correct_files']),
                         (22,19,12,11))
        self.assertEqual(totals['pass'],totals['success_retested_pass']+totals['success_untested_file'])
        self.assertEqual(totals['verified_repair'],totals['repaired_regression'])
        self.assertEqual(totals['reported_tokens'],sum(r['tokens'] for r in data['rows'] if r['branch']=='primary'))
        self.assertEqual(totals,report.aggregate([r for r in data['rows'] if r['branch']=='primary'])['counts'])
        self.assertEqual(report.aggregate([])['per_correct_delivery']['reported_tokens'],None)

    def test_interruption(self):
        data=read(report.BASE/'yield-0022.json')
        row=next(v for v in data['rows'] if not v['audited'])
        self.assertEqual(report.aggregate([row])['counts']['null'],1)
        with self.assertRaises(ValueError):
            report.aggregate([dict(row,reward=0)])

    def test_lab(self):
        data=read(report.BASE/'trim-lab.json')
        self.assertEqual(data['sources'][Path(lab.__file__).name],sha(Path(lab.__file__)))
        self.assertFalse(data['industrial_admission'])
        for info in data['cases'].values():
            records=info['evidence']
            self.assertEqual([r['mask'] for r in records],list(range(1,len(records)+1)))
            self.assertEqual(Counter(r['outcome'] for r in records),
                             {k:v for k,v in info['counts'].items() if k!='observations'})
