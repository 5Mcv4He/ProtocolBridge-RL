from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from research import cross_model_first_transfer as f


class TestFirstTransfer(TestCase):
    @staticmethod
    def logs(role):
        return ['CASE %d %d %d %d pass'%k for k in sorted(f.schedule(role))]+['COMPLETE']

    def test_counts_and_schedules(self):
        for role,n in zip(f.ROLES,(54,270,270)):
            rows = f.cases('\n'.join(self.logs(role)),role)
            self.assertEqual(len(rows),n)
        self.assertTrue(f.schedule('public')<f.schedule('terminal'))
        self.assertNotEqual(f.schedule('terminal'),f.schedule('heldout'))

    def test_malformed_or_missing_execution(self):
        log = self.logs('public')
        for bad in (log[:-1],log[1:],log+[log[0]],log+['ERROR: aborted'],log+['COMPLETE'],
                    [log[0].replace('pass','fake')]+log[1:],self.logs('terminal')):
            with self.assertRaises(ValueError):
                f.cases('\n'.join(bad),'public')

    def test_out_of_domain(self):
        with self.assertRaises(ValueError):
            f.render('other',dict(reset=1,stall=3,address=1))
        with self.assertRaises(ValueError):
            f.schedule('private')

    def test_frozen_parent_and_rejected_edit(self):
        root = f.HOME/'paired-study'
        if not (root/'interruptions'/(f.KEY+'.json')).exists():
            self.skipTest('Requires published interrupted proposal')
        original = f.parent(root)
        self.assertEqual(len({text for _,text in f.variants(original)}),24)
        for value in (True,-1,2,0.0):
            with self.assertRaises(ValueError):
                f.render(original,dict(reset=value,stall=3,address=1))
        with TemporaryDirectory() as d, patch.object(f,'exercise') as sim:
            p = Path(d)/'bridge.sv'
            p.write_text(original+'\n')
            r = f.Grader(root,[],[]).grade(p,p.parent/'result','public')
            self.assertIsNone(r['reward'])
            self.assertEqual(r['category'],'invalid_submission')
            sim.assert_not_called()
        f.verify(root,f.read(root/'first-transfer.json'))
