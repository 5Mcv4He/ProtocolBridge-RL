from unittest import TestCase
from research.phase_iv import scan_gate as gate
from research.phase_iv.scan_suite import c,check,allocation


class Shadow(TestCase):
    def test_controls(self):
        report = gate.a.v.read(gate.ROOT/'shadow.json')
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
        self.assertIsNotNone(check.policy(src.replace('host_sel','host_x')))

    def test_collisions(self):
        # Distinct host priority alone may not be visible in the first owner failure.
        p = next(c.targets())
        self.assertEqual(gate.challenge(p,'paired','public'),gate.challenge(p,'owner','public'))
        self.assertNotEqual(gate.challenge(p,'paired','public'),gate.challenge(p,'collision','public'))

    def test_trace(self):
        for role in ('public','terminal','heldout'):
            rows = list(check.steps.schedule(role))
            self.assertTrue(any(m and phase==2 and op==2 and w for _,m,phase,op,_,_,_,w,_,_ in rows))
            self.assertTrue(any(r[0] and q[1] and q[2]==0 for q,r in zip(rows,rows[1:])))
            self.assertTrue(any(r[1]==0 and r[3]==3 and r[7] for r in rows))
