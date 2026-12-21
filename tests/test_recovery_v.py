import unittest
from collections import defaultdict
from research.phase_v import recovery, preservation, workbench, research


class RepairChecks(unittest.TestCase):
    def test_first_removed_and_regression(self):
        r = preservation.compare(8,{0,2,3},{2,7})
        self.assertEqual((r['before'],r['after'],r['corrected'],r['regressed']),(3,2,2,1))
        self.assertEqual((r['removed_first'],r['first_new'],r['unchanged_good']),(True,7,4))
        with self.assertRaises(ValueError):
            preservation.compare(8,{0},{8})

    def test_natural_pairs(self):
        bank = workbench.BANKS['recovery']
        paired = defaultdict(dict)
        for i,s,p in bank.catalog():
            paired[s['parent_trial']][s['arm']] = (s,p)
        self.assertEqual(paired.keys(),recovery.eligible().keys())
        extras = set()
        for t,both in paired.items():
            x,p = both['plain']
            y,q = both['archive']
            self.assertEqual(x['initial'],y['initial'])
            self.assertEqual(x['initial'],recovery.eligible()[t]['source'])
            self.assertNotEqual(x['spec'],y['spec'])
            self.assertTrue(q.text.startswith(p.text))
            self.assertEqual(p.src,q.src)
            for key in ('task','limits','verifier','feedback','bank'):
                self.assertEqual(x[key],y[key])
            if recovery.supplement(p.c):
                extras.add(p.c.name)
        self.assertEqual(extras,{'burst_audit_elastic_abort_scoreboard_v1',
                                 'qualified_edge_both_clear_design_v1'})
        self.assertEqual(len(list(research.blocks(bank,3))),16)

    def test_broken_revision_chain(self):
        doc = dict(initial={'target.sv':'a'},trace=[
            dict(executed=True,action=dict(tool='test'),
                 observation=dict(status='FAIL',category='transition_mismatch',source_sha256='stale'))])
        with self.assertRaises(ValueError):
            preservation.pair(doc)
