import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from research import cross_model_trim_history as history
from research import cross_model_trim_paths as paths
from research import cross_model_trim_starts as starts
from research.cross_model_checkpoint import sha, read
from research.cross_model_trim_gate import TRIALS


class TrimHistory(unittest.TestCase):
    def test_historical_exposure(self):
        data=read(paths.PROOF)
        self.assertEqual(data['checker'],sha(Path(history.__file__)))
        self.assertEqual(history.summary(data['groups']),data['summary'])
        self.assertEqual(data['summary']['public_counts']['delivered_counts'],10)
        self.assertEqual(data['summary']['category']['delivered_counts'],0)
        for arm,field,value in [('public_counts','delivered',False),('category','counts_seen',True)]:
            groups=deepcopy(data['groups'])
            test=next(iter(groups.values()))[arm]['tests'][0]
            test[field]=value
            with self.assertRaises(ValueError):
                history.summary(groups)

    def test_lengths_and_collisions(self):
        grade=dict(category='insufficient_detection',reward=0,verification_complete=True,
                   checked=12,distinct_signatures=3,compile_exit=0,simulation_exit=0)
        self.assertEqual(history.describe(grade,2,3,3)['reason'],'length')
        with self.assertRaises(ValueError):
            history.describe(grade,4,3,3)
        with self.assertRaises(ValueError):
            history.describe(dict(grade,compile_exit=1),2,3,3)
        self.assertEqual(history.describe(dict(grade,distinct_signatures=2),3,3,3)['reason'],'collision')

    def test_order_and_repetition(self):
        capture=[[7],[8],[7]]
        self.assertTrue(paths.frontier(capture,{5,7},[[7],[7]])['can_delete_to_minimum'])
        self.assertFalse(paths.frontier(capture,{5,7},[[7],[8]])['can_delete_to_minimum'])
        with self.assertRaises(ValueError):
            paths.frontier(capture,{5,7},[[7],[7],[8]])

    def test_material(self):
        report=read(starts.PATHS)
        self.assertEqual(report['source'],sha(Path(paths.__file__)))
        self.assertEqual(report['counts'],paths.summarize(report['results']))
        bank=starts.inventory()
        self.assertEqual(bank,read(paths.PROOF.with_name('trim-starts.json')))
        self.assertEqual(sum(v['identity']=='restricted_candidate' for v in bank['results'].values()),5)
        for trial in TRIALS:
            with TemporaryDirectory() as tmp:
                root=Path(tmp)/'starter'
                info=starts.material(trial,root)
                self.assertEqual(info['initial'],sha(root/'tests.json'))
                self.assertEqual(info['spec'],sha(root/'spec.md'))
                self.assertGreater(info['equal_length_negatives'],0)
                self.assertFalse(info['industrial_admission'])
        for trial in ('av4-t-01','av4-t-02','av4-t-03'):
            with TemporaryDirectory() as tmp,self.assertRaises(ValueError):
                starts.material(trial,Path(tmp)/'forbidden')
