from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_v import clocked_entry as ops


class CurrentPairing(unittest.TestCase):
    def test_transition(self):
        rows = list(ops.receipts('transition'))
        self.assertEqual(list(ops.current.transitions()),rows)
        self.assertEqual(len({r['problem'] for r in rows}),124)
        self.assertEqual(sum(r['updated'] for r in rows),24)
        for r in rows:
            self.assertEqual(r['updated'],r['before']!=r['after'])
            self.assertEqual(r['updated'],r['old_verifier']!=r['verifier'])
        previous = {i["key"] for i,_,_ in ops.current.old.BRIDGE.catalog()}
        self.assertEqual(len(previous),2)
        self.assertFalse(previous.intersection(r['problem'] for r in rows if r['updated']))

    def test_no_grade_downgrade(self):
        bank = ops.qualified()
        for (before,s,_),(after,t,_) in zip(ops.current.old.CASES.catalog(),bank.catalog(),strict=True):
            if before==after:
                continue
            with TemporaryDirectory() as tmp:
                with self.assertRaises((KeyError,ValueError)):
                    bank.bind(s,Path(tmp)/'stale')
                _,paths,_,_ = bank.bind(t,Path(tmp)/'new')
                self.assertEqual(set(paths),{'spec.md','target.sv'})
            break
        else:
            self.fail('No changed entry')

    def test_paired_controls(self):
        groups = Counter((r['label'],r['reward']) for r in ops.receipts('gate'))
        self.assertEqual(groups,{('draft',0):124,('own',1):124,('alternate',1):124,('opposite',0):124})
        rows = list(ops.receipts('challenge'))
        self.assertEqual(len(rows),72)
        self.assertEqual(len({r['trial'] for r in rows}),6)
        for r in rows:
            expected = not (r['protocol']=='after' and r['variant']=='original' and r['stage']!='public')
            self.assertEqual(r['reward'],int(expected))
