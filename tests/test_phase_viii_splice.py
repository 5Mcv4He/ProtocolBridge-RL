import os
import unittest
from research.phase_viii import splice, receipts, probes, protection


class SelectionAudit(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('IV') and os.environ.get('YS'),'Icarus and Yosys required')
    def test_bus_replay(self):
        _,t,src=next(row for row in splice.unique() if row[1]['panel']=='historical')
        ref,grader=splice.source(t)
        self.assertEqual(splice.bus_compare(ref,src,grader)['outcome'],'bounded')
        self.assertEqual(splice.bus_compare(ref,t['draft'],grader)['outcome'],'different')

    def test_real_gain_is_one_site_specific(self):
        report=splice.analyze(False)
        self.assertEqual(report['correct_only'],report['uses'])
        self.assertEqual(report['files'],11)
        self.assertEqual(sum(report['bounded'].values()),report['files'])
        self.assertEqual(len(report['families']),6)

    def test_preference_denominators(self):
        pairs=splice.preferences()
        self.assertEqual(sum(len(x['runs']) for x in pairs),19)
        for column,size in [('problem',8),('accepted_file',11),('source',6)]:
            self.assertEqual(len({r[column] for r in pairs}),size)
        self.assertEqual(len({(r['problem'],r['chosen'],r['rejected']) for r in pairs}),15)
        self.assertTrue(all(sum(a!=b for a,b in zip(r['chosen'].splitlines(),
                          r['rejected'].splitlines(),strict=True)) == 1 for r in pairs))

    def test_mismatched_protection_rejected(self):
        jobs=list(receipts.load('field',receipts.OUT))
        rows=list(receipts.load('protect',receipts.OUT))
        self.assertEqual(protection.reconcile(rows,jobs)['varied']['splice']['n'],256)
        with self.assertRaises(ValueError):
            protection.reconcile(rows[:-1],jobs)
        with self.assertRaises(ValueError):
            protection.reconcile(rows+rows[:1],jobs)

    def test_exposure_and_completeness(self):
        rows=list(receipts.load('decisions',receipts.OUT))
        trials={r['run']:None for r in rows if r['strategy']=='model'}
        probes.reconcile(rows,trials)
        deltas=probes.paired(rows)
        self.assertGreater(deltas['extend']['after_oracle'],deltas['extend']['before_oracle'])
        self.assertEqual(deltas['adaptive9']['n'],deltas['extend']['n'])
        with self.assertRaises(ValueError):
            probes.reconcile(rows[:-1],trials)
        with self.assertRaises(ValueError):
            probes.reconcile(rows+rows[:1],trials)
