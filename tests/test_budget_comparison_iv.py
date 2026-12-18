from unittest import TestCase
from research.phase_iv import paired,budget,delivery


class Synthesis(TestCase):
    def test_all_assigned(self):
        names = [s+'-budget' for s in ('stereo','scan','pixel','page','pin')]+['burst-scope']
        rows = [r for r,d in delivery.observations(names)]
        result = paired.audit(rows)
        expected = budget.v.read(budget.ROOT/'paired-budget.json')
        self.assertEqual({str(k):dict(x) for k,x in result['arms'].items()},expected['arms'])
        self.assertEqual(result['differences'],expected['differences'])
        self.assertEqual(result['pairs'],expected['pairs'])
        self.assertEqual(sum(result['pairs'].values()),316)
        _,a,b = next(paired.match(rows))
        for invalid in ([a],[a,b,a],[a,dict(b,limits=dict(b['limits'],actions=99))],
                        [a,dict(b,start='unexpected')]):
            with self.assertRaises(ValueError):
                list(paired.match(invalid))
