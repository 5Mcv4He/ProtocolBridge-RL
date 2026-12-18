from unittest import TestCase
from research.phase_iv import page_gate as gate
from research.phase_iv.page_suite import c,check,allocation


class Page(TestCase):
    def test_controls(self):
        report = gate.a.v.read(gate.ROOT/'page.json')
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
        self.assertIsNotNone(check.policy(src.replace('geometry','host_x')))

    def test_masked(self):
        for p in c.targets():
            self.assertEqual(gate.challenge(p,'dual','public'),gate.challenge(p,'tail','public'))
            self.assertNotEqual(gate.challenge(p,'dual','public'),gate.challenge(p,'commit','public'))

    def test_stream(self):
        for p in c.targets():
            rows = list(check.steps.trace(p,'public'))
            self.assertEqual({z[4] for _,z in rows if z[3]},set(range(4)))
            self.assertTrue(any(z[3] and x[4] for x,z in rows))
            self.assertTrue(all(z[2]==int(p.restart) for x,z in rows if x[1:4]==(1,1,1) and not x[0]))
            self.assertTrue(all(not z[-1] for _,z in rows if not z[-2]))
            self.assertTrue(all(z[1]==0x4f4e for x,z in rows if x[3] and z[0]))
