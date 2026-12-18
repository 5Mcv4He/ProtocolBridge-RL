import json
from pathlib import Path
import unittest
from research.phase_ii import credit


class CreditLedger(unittest.TestCase):
    def test_retirement_witnesses(self):
        data=Path('experiments/phase-ii/credit.jsonl').read_text().splitlines()
        self.assertEqual(len(data),26)
        by_task={}
        passing=[]
        for row,(task,k,material,src,original) in zip(map(json.loads,data),credit.cases(),strict=True):
            self.assertEqual([row['task'],row['case'],row['source'],row['bench'],row['original']],
                             [task,k,credit.fingerprint(src),credit.fingerprint(material[0]),original])
            if original=='pass' or k=='retire':
                self.assertEqual(row['status'],'pass')
                self.assertEqual(row['observations'],4040)
                if original:
                    passing.append(src.rstrip('\n'))
            else:
                self.assertEqual((row['status'],row['check']),('counterexample','aw_credits'))
                self.assertEqual(int(row['actual'],16),int(row['expected'],16)+1)
                if original=='invalid_submission':
                    self.assertEqual((row['source'],row['index']),(credit.EXTRA,9))
            if not original:
                by_task.setdefault(task,set()).add(k)
        self.assertEqual((len(passing),len(set(passing))),(16,3))
        self.assertEqual(len(by_task),3)
        self.assertTrue(all(v=={'retire','access','valid'} for v in by_task.values()))
