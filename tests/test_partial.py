from unittest import TestCase
from research.phase_iii import partial as p, partial_study as study


class PartialTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seeds = p.parents()

    def test_origin(self):
        self.assertEqual(len(self.seeds),11)
        for seed in self.seeds.values():
            self.assertEqual(sum(p.outcomes(seed.case,seed.text)),1)
            self.assertEqual(sum(p.outcomes(seed.case,seed.start(False))),0)
            self.assertEqual(sum(p.outcomes(seed.case,seed.case.input(True))),2)
            data=p.v.read(p.w.receiver.ROOT/'pin-study'/(seed.trial+'.json'))
            self.assertEqual(data['trace'][seed.step-1]['action']['content'],seed.text)

    def test_interventions(self):
        jobs = list(p.allocation(self.seeds))
        self.assertEqual(len({s['trial'] for s in jobs}),88)
        self.assertEqual(len({s['condition'] for s in jobs}),22)
        for key in self.seeds:
            self.assertEqual({(s['block'],s['arm']) for s in jobs if s['task']==key},
                             {(i,a) for i in (0,1) for a in ('Z','R','Z+','R+')})

    def test_delivery(self):
        rows = list(study.audit(p.w.receiver.ROOT/'partial-study'))
        with self.assertRaises(ValueError):
            study.compare(rows[1:])
        self.assertEqual({s['starts'] for s in study.report(rows)['arms'].values()},{22})
