from unittest import TestCase
from research.phase_iv import pixel_gate as gate
from research.phase_iv.pixel_suite import c,check,allocation


class Display(TestCase):
    def test_controls(self):
        report = gate.a.v.read(gate.ROOT/'view.json')
        self.assertEqual([v['runs'] for v in gate.audit(report)],[192,16])
        report['open'][0]['reward'] = 0
        with self.assertRaises(ValueError):
            list(gate.audit(report))
        self.assertEqual(len({s['condition'] for s in allocation()}),56)

    def test_policy(self):
        src = next(c.targets()).program('parallel')
        self.assertIsNone(check.policy(src))
        self.assertIsNone(check.policy(src.replace('input wire','input logic')))
        for bad in ('initial $finish;', 'assign a = u.b;', 'endmodule module extra;',
                    'always #55 a=0;', 'always @* a = `PIN;', 'bind x y z();'):
            self.assertIsNotNone(check.policy(src.replace('endmodule',bad+' endmodule')))
        self.assertIsNotNone(check.policy(src.replace('known','host_x')))

    def test_masked(self):
        for p in c.targets():
            self.assertEqual(gate.challenge(p,'dual','public'),gate.challenge(p,'lane','public'))
            self.assertNotEqual(gate.challenge(p,'dual','public'),gate.challenge(p,'stalls','public'))

    def test_stream(self):
        for p in c.targets():
            rows = list(check.steps.trace(p,'public'))
            self.assertTrue(any(not z[1] and not z[0] for z,_ in rows))
            self.assertTrue(all(pair==(0,0) for z,pair in rows if z[0] or not z[1]))
            self.assertEqual({pair[0] for _,pair in rows},set(range(8))-{3,7})
            self.assertTrue(any(z[0] and not z[1] for z,_ in rows))
