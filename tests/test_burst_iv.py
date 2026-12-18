from unittest import TestCase
from research.phase_iv import burst_gate as g


class Burst(TestCase):
    def test_full_streams(self):
        report = g.a.v.read(g.ROOT/'burst.json')
        self.assertEqual([x['runs'] for x in g.audit(report)],[192,16])
        self.assertEqual(g.coverage(report)['masked_edges'],332)
        report['whole'][0]['observations'] -= 1
        with self.assertRaises(ValueError):
            g.coverage(report)

    def test_snapshot_and_mask(self):
        for p in g.c.targets():
            stream = g.nominal(p,'public')
            self.assertEqual(stream[4][2:4],(int(p.bypass),)*2)
            self.assertEqual(stream[6][2:],(1,1,int(not p.dominant)))
            self.assertEqual(stream[9][2:4],(int(not p.forget),0))
            self.assertEqual(g.challenge(p,'skip','terminal')['index'],4 if p.bypass else 5)

    def test_addresses_not_observable_on_data_beats(self):
        for p in g.c.targets():
            diff = g.differences(p,'redirect','public')
            self.assertEqual(diff[0][0],4 if p.bypass else 6)
            self.assertNotEqual(diff,g.differences(p,'dual','public'))
