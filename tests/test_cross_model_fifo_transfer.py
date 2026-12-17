import json
import unittest

from research import cross_model_fifo_transfer as transfer


class DepthTwoRepairs(unittest.TestCase):
    def test_original_and_every_subset(self):
        record = transfer.read(transfer.FILE)
        self.assertEqual(record['model_starts'],0)
        self.assertFalse(record['industrial_admission'])
        self.assertEqual(record['generator'],transfer.sha(transfer.__file__))
        budgets = []
        for trial in transfer.IDS:
            item = record['records'][trial]
            row,rows = transfer.load(trial)
            self.assertEqual(transfer.signatures(rows),item['signatures'])
            if 'positive' in item:
                self.assertEqual(item['positive']['reward'],1)
                with self.assertRaises(ValueError):
                    transfer.material(trial)
                continue
            spec,starter,original,fixed,rejected = transfer.material(trial)
            self.assertEqual(starter,row['submission'])
            self.assertEqual(original,rows)
            self.assertEqual(rejected,item['smaller_rejected'])
            self.assertEqual(transfer.signatures(fixed),5)
            n = transfer.lab.changes(original,fixed)
            budgets.append(n)
            self.assertIn(f'at most {n} integer fields',spec)
            self.assertEqual([run['reward'] for run in item['subset_runs']],[0]*(2**n-1)+[1])
            with self.assertRaisesRegex(ValueError,'Edit budget'):
                transfer.check(rows,json.dumps(fixed).encode(),n-1,[],[])
            with self.assertRaisesRegex(ValueError,'No insertion'):
                transfer.check(rows,json.dumps(fixed[:-1]).encode(),n,[],[])
        self.assertEqual(sorted(budgets),[1,1,1,4])

    def test_unknown_parent_rejected(self):
        with self.assertRaises(ValueError):
            transfer.material('unknown')
