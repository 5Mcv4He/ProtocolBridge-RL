from unittest import TestCase
from research.phase_iv import scan_wire as w


class Scan(TestCase):
    def test_summary(self):
        r = w.json.loads((w.ROOT/'scan.json').read_text())
        self.assertEqual(sum(w.audit(r).values()),20)
        r['tests']['previous'] -= 1
        with self.assertRaises(ValueError):
            w.audit(r)

    def test_switch(self):
        cmds,pins = [],[]
        for compact in (False,True):
            cmds.append(dict(cmd_type='DR',offset=len(pins),cmd_length="'d16",cmd_dr_tdi="'h40a1"))
            ctrl = '0100'+'0'*15+'1100'
            data = '0000'+f'{0x40a1:016b}'[::-1]+'000'
            out = 'zzzz'+(data[4:-3] if compact else '0'*16)+'zzz'
            for m,d,r in zip(ctrl,data,out,strict=True):
                lanes = [m+d+r] if not compact else [v+'0z' for v in (str(1-int(d)),m,r)]
                pins.extend('1'+x+'11'+x for x in lanes)
        self.assertEqual(w.decode(pins,cmds)['bits'],32)
        broken = pins.copy()
        broken[-10] = '110z1110z'
        with self.assertRaisesRegex(ValueError,'previous'):
            w.decode(broken,cmds)
