import unittest
from copy import deepcopy
from research.phase_viii import boundary, report, stats, probes, study, receipts
from research.phase_vi.pipeline import read


class Accounting(unittest.TestCase):
    def test_freeze(self):
        self.assertEqual(boundary.protocol(), read(receipts.OUT/'design.json'))
        labels = boundary.audit()
        self.assertEqual(labels['reserve']['observed'],15)
        self.assertEqual(labels['exotic']['observed'],0)
        self.assertEqual(sum(b['n'] for b in boundary.protocol()['blocks'].values()),3984)
        self.assertEqual(len(study.material('field')[1]['test']),128)

    def test_extension(self):
        for x,y in zip(probes.BANK,probes.sequences(33),strict=True):
            self.assertEqual(y[:9],x)
        with self.assertRaises(ValueError):
            probes.sequences(100)

    def test_duplicate_order(self):
        line = dict(id='same/0/3/0',strict=True,passed=True,starter='shared',fenced=False)
        with self.assertRaises(ValueError):
            stats.summarize([dict(run='invalid',grade=dict(rows=[line]*4))])

    def test_plans(self):
        keys = {k+'-'+a.split('-')[1] for k,cfg in study.STUDIES.items() for a in cfg.arms}
        for a,b in report.contrasts():
            self.assertIn(a,keys)
            self.assertIn(b,keys)
        with self.assertRaises(ValueError):
            study.plan('newb','712-varied')

    def test_tamper(self):
        if not (receipts.OUT/'pins.json').exists():
            self.skipTest('Final public release required')
        run = next(receipts.load('first',receipts.OUT))
        receipts.validate('first','712-base',run,{})
        for key in ('result','grade'):
            other = deepcopy(run)
            r = other[key]['rows'][0]
            if key == 'result':
                r['text'] += ' '
            else:
                r['strict'] = not r['strict']
            with self.assertRaises(ValueError):
                receipts.validate('first','712-base',other,{})
