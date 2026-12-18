"""The repair qualification cannot substitute for a distinct full design gate."""
from copy import deepcopy
from unittest import TestCase
from research.phase_iv import routes


class FullDesign(TestCase):
    def test_gate(self):
        rows = routes.v.read(routes.ROOT/'router-design-gate.json')
        admitted = list(routes.allocation(rows))
        self.assertEqual(len(admitted),5)
        old = {r['task']:r for r in routes.prior.allocation()}
        for s in admitted:
            repair = old[s['task']]
            for k in ('spec','verifier'):
                self.assertEqual(s[k],repair[k])
            for k in ('initial','condition'):
                self.assertNotEqual(s[k],repair[k])
        for k in ('label','source','initial','spec','receipt'):
            bad = deepcopy(rows)
            bad[0][k] = ''
            with self.assertRaises(ValueError):
                list(routes.allocation(bad))
        bad = deepcopy(rows)
        bad[-1]['supplement'].pop('cancel_aw')
        with self.assertRaises(ValueError):
            list(routes.allocation(bad))

    def test_public_replay(self):
        from research.phase_iv import budget,reader
        trials = list(budget.records('router-design'))
        self.assertEqual(len(trials),5)
        seen,files = set(),{}
        for row,d in trials:
            reader.verify(dict(row,parent=None),d,seen,files)
            self.assertEqual(d['audit']['tests'],2)
            self.assertEqual(row['untested'],row['submitted'])
        totals = budget.panel([r for r,_ in trials])
        self.assertEqual(totals['rewards'],{'1':1,'0':3,'None':1})
        self.assertEqual(len(seen),totals['requests'])
        self.assertEqual(totals['tokens'],900847)
