import unittest

from research.phase_iv6 import uart
from task_families.uart_frame import design,score


class Frames(unittest.TestCase):
    def test_industrial(self):
        self.assertEqual(uart.verify_industrial(),20)

    def test_deadline_and_parity(self):
        for p in design.targets():
            rows = list(score.vectors(p,'public'))
            self.assertEqual(rows[0],(0,1,0,3))
            byte = rows[1][2]
            bits = [0]+[int(c) for c in f'{byte:08b}'[::-1]]
            if p.parity:
                bits.append(sum(bits)%2)
            bits.append(1)
            n = 16*p.length
            self.assertEqual([s[-1] for s in rows[1:n+1]],[x for x in bits for _ in range(16)])
            self.assertEqual(rows[n+1],(1,1,byte^255,3))

    def test_untrusted_source_rules(self):
        for p in design.targets():
            policy = uart.grader(p).policy
            for k in uart.controls(p):
                self.assertIsNone(policy(design.source(p,k)))
            self.assertTrue(policy(p.header+'initial $finish; endmodule'))
            self.assertTrue(policy(p.header.replace('[7:0]','[6:0]')+'endmodule'))

    def test_paired_contract(self):
        groups = {}
        for slot,spec,src,p in uart.catalog():
            self.assertEqual(slot['initial'],uart.fingerprint(src))
            self.assertEqual(slot['spec'],uart.fingerprint(spec))
            groups.setdefault(p,set()).add((slot['initial'],slot['spec'],slot['verifier']))
        self.assertEqual(len(groups),4)
        for g in groups.values():
            self.assertEqual(len(g),5)
            self.assertEqual(len({(spec,verifier) for _,spec,verifier in g}),1)
