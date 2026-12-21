import unittest
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import read,digest
from research.phase_v import catalog,withdrawal,edge_review,short_runs

BASE = Path('experiments/phase-v')


class TransferTests(unittest.TestCase):
    def test_witnesses(self):
        seen = set()
        for doc in read(BASE/'development/supervisors-round3-from012/records.jsonl'):
            slot = doc['slot']
            if slot['trial'] in edge_review.PINS:
                seen.add(slot['trial'])
                self.assertEqual(doc['audit']['reward'],0)
                edge_review.evidence(slot,doc['submission'])
                with self.assertRaises(ValueError):
                    edge_review.evidence(slot,doc['submission']+' ')
        self.assertEqual(seen,set(edge_review.PINS))

    def test_frame_coverage(self):
        withdrawal.gate()
        for name in withdrawal.OBJECTS:
            self.assertGreater(withdrawal.material(name)[2],900)
        path = BASE/'withdraw3093.jsonl'
        self.assertEqual(digest(path),'a9020c9ce2a4e527f5425b8fccd47d732ccac71f1e945cdc3641d95f36b1f54f')
        records = list(read(path))
        self.assertEqual(len(records),276)
        self.assertEqual(sum(r['reward'] for r in records),143)
        wrong = [r for r in records if r['reward']==1 and r['status']=='counterexample']
        self.assertEqual(len(wrong),5)
        self.assertEqual(sum(r['family']=='spmi' for r in wrong),1)

    @unittest.skipUnless(os.getenv('PB_IV'),'Set PB_IV to an Icarus prefix')
    def test_reject_old_spmi(self):
        doc, = [r for r in read(BASE/'development/frames-round2-from048/records.jsonl')
                if r['slot']['trial']=='frames-round2-053']
        item, = [r for r in catalog.select('comprehensive',task=doc['slot']['task'])
                 if r['bank']=='frames' and r['initial']==doc['slot']['initial']]
        with TemporaryDirectory() as root:
            src = Path(root)/'target.sv'
            src.write_bytes(doc['submission'].encode())
            result = catalog.operate(item,Path(root)/'out',src,Path(os.environ['PB_IV']))
            self.assertEqual((result['original_reward'],result['reward']),(1,0))
            self.assertEqual(result['category'],'frame_withdrawal_mismatch')

    def test_compact(self):
        report, = read(BASE/'short-runs.jsonl')
        path = BASE/'short-observations.jsonl'
        self.assertEqual(report['detail'],digest(path))
        data = list(read(path))
        self.assertTrue(all('messages' not in r and r['partition']!='evaluation' for r in data))
        self.assertEqual(short_runs.report(data),report['overall'])
        self.assertEqual((report['candidates'],report['overall']['success']),(0,39))
        self.assertEqual(report['overall']['correct_distinct']['behavior'],15)
