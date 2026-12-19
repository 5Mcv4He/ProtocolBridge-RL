from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from research.phase_iv5 import matched, width, planner, consumer, suite
from task_families.byte_walk import design, score, independent, patterns


class Matched(TestCase):
    def test_frozen_starts(self):
        slots = suite.slots('standard')
        self.assertEqual(len(slots),192)
        self.assertEqual(len({s['trial'] for s in slots}),192)
        self.assertEqual(len({s['condition'] for s in slots}),64)
        for key,g in consumer.report.strata(slots,['task']).items():
            self.assertEqual(len({s['spec'] for s in g}),1)
            self.assertEqual(len({s['verifier'] for s in g}),1)
            self.assertEqual(Counter(s['initial'] for s in g).most_common()[-1][1],3)
            self.assertEqual(len({s['initial'] for s in g}),4)
        with TemporaryDirectory() as tmp:
            f = Path(tmp)
            matched.materialize(slots[0],f)
            (f/'target.sv').write_text('changed')
            with self.assertRaises(ValueError):
                matched.materialize(slots[0],f)

    def test_reject_edited_verifier(self):
        slot = dict(suite.slots('width')[0],verifier='stale')
        with TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            width.materialize(slot,Path(tmp))

    def test_ledger(self):
        rows = matched.v.read(consumer.FIRST)
        result = planner.propose(rows,'research',4,2,11500000)
        slots = result['plan_order']
        self.assertEqual(len(slots),128)
        self.assertEqual({s['limits']['requests'] for s in slots},{16})
        self.assertEqual(len(planner.propose(rows,'production',4,1,1)['plan_order']),0)
        item = dict(trial=slots[0]['trial'],slot=matched.v.api.digest(slots[0]),state='uncertain')
        self.assertEqual(planner.pending(result,[item]),slots[1:])
        with self.assertRaises(ValueError):
            planner.pending(result,[item,item])
        with self.assertRaises(ValueError):
            planner.propose(rows[:-1],'research',4,2,11500000)

    def test_frozen_study(self):
        seen = set()
        for name in ('matched-r1','controller','pilot'):
            for row,doc in consumer.read(name,seen):
                self.assertEqual(doc['terminal']['reward'],row['reward'])
        self.assertEqual(len(seen),1658)
        self.assertEqual(suite.baseline()['design']['success'],5)

    def test_transaction_oracle(self):
        for p in design.targets():
            for role in ('public','terminal','heldout'):
                rows = list(score.schedule(p,role))
                independent.audit(p,rows)
                rows[1] = rows[1][0],(0,)*8
                with self.assertRaises(ValueError):
                    independent.audit(p,rows)

    def test_bist(self):
        self.assertEqual(len(suite.slots('diagnosis')),30)
        self.assertEqual(len({patterns.analytic(x) for x in patterns.cases()}),8)
        all_hits = patterns.analytic([0,2,1,1])
        self.assertTrue(patterns.sufficient([all_hits],'detect'))
        self.assertFalse(patterns.sufficient([all_hits],'isolate'))
        for bad in ('[[true,2,0,0]]','[[1,16,0,0]]','[]','[[0,1,1,0],[0,1,1,0]]'):
            self.assertIsNone(patterns.parse(bad,'minimum'))
