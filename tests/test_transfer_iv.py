from collections import Counter
from pathlib import Path
from unittest import TestCase,skipUnless
import os
from research.phase_iv import transfer as t,write_log as log


class Coverage(TestCase):
    def test_matrix(self):
        data = t.v.read(t.budget.ROOT/'transfer.json')
        self.assertEqual(set(data),set(t.suite.GATES))
        pairs = Counter()
        for label,rows in data.items():
            self.assertEqual(t.analyze(label,rows)['mismatches'],0)
            pairs.update(t.analyze(label,rows)['pairs'])
            with self.assertRaises(ValueError):
                t.analyze(label,rows+[rows[-1]])
        self.assertEqual(pairs,{'interface':27,'functional':179})

    @skipUnless(os.getenv('PB_IV'),'Needs Icarus')
    def test_engineering_replay(self):
        data = t.v.read(t.budget.ROOT/'transfer.json')
        for label,rows in data.items():
            for x,y in zip(rows,t.run(label,Path(os.environ['PB_IV'])),strict=True):
                for k in ('compile_s','simulation_s'):
                    x.pop(k,None)
                    y.pop(k,None)
                self.assertEqual(x,y)

    def test_backward_oracle(self):
        for p in log.a.inventory().values():
            for role in ('public','terminal','heldout'):
                rows = list(log.a.check.steps.trace(p,role))
                self.assertEqual([a for _,a in rows],list(log.historian(p,[b for b,_ in rows])))

    @skipUnless(os.getenv('PB_IV'),'Needs Icarus')
    def test_write_challenges(self):
        data = list(log.run(Path(os.environ['PB_IV'])))
        self.assertEqual(Counter(z['status'] for z in data),{'pass':16,'counterexample':48})
        self.assertTrue(all(z['count']==6216 for z in data))

    @skipUnless(os.getenv('PB_IV'),'Needs Icarus')
    def test_burst_artifacts(self):
        from research.phase_iv import burst_preservation as preservation
        iv = Path(os.environ['PB_IV'])
        self.assertEqual(t.v.read(t.budget.ROOT/'burst-preserve.json'),preservation.analyze(iv))
        saved = t.v.read(t.budget.ROOT/'burst-transfer.json')
        delivered = [x for x in saved if x['trials']]
        self.assertEqual(len(delivered),87)
        self.assertEqual(len({s for x in delivered for s in x['trials']}),88)
        self.assertEqual({x['status'] for x in delivered},{'pass'})
        for x,y in zip(saved,log.run(iv,include=True),strict=True):
            for k in ('compile_s','simulation_s'):
                x.pop(k)
                y.pop(k)
            self.assertEqual(x,y)
