import unittest
from research import bridge_acceptance as a


def log():
    """Synthetic control for the log parser only. Times are in ps."""
    lines = []
    for n in range(48):
        data = 0x98760010 ^ n
        addr = 0x80001000 + 4*n
        strobe = n%16
        t = 100000*n+5000
        lines.append(f'PB_A {n} {t+30000*(16<=n<32)} {addr:x}')
        lines.append(f'PB_W {n} {t+30000*(n>=32)} {data:x} {strobe:x}')
        for i,key in enumerate(('SETUP','WAIT','WAIT','ACCESS')):
            lines.append(f'PB_{key} {n} {t+50000+i*10000} 0 0 1 {int(i>0)} {int(i==3)} 1 '
                         f'{addr:x} {data:x} {15-strobe:x} {addr:x} {data:x} {strobe:x} 0')
        lines.append(f'PB_B {n} 0')
    return '\n'.join(lines+['PB_DONE 48'])


class TestAcceptance(unittest.TestCase):
    def test_missing_change_or_incomplete_log_is_not_a_verdict(self):
        valid = log()
        self.assertEqual(a.inspect(valid,'strobe')['violations'],0)
        for altered in (valid.replace('PB_DONE','PB_STOP'),valid.replace('PB_WAIT','PB_ACCESS',1),
                        valid.replace('55000','54999',1),valid.replace(' f 80001000',' 0 80001000',1),
                        valid.replace('PB_W 32','PB_W 31',1)):
            with self.assertRaises(ValueError):
                a.inspect(altered,'strobe')

    def test_frozen_evidence(self):
        receipt = a.read(a.EXPERIMENT/'write-capture.json')
        self.assertEqual(receipt['policy'],a.plan())
        rows = receipt['results']
        self.assertEqual(set(rows),set(receipt['policy']['cases']))
        self.assertEqual(len({v['archive'] for v in rows.values()}),24)
        for key,src,change in a.cases():
            label = key+'-'+change
            r = rows[label]
            self.assertEqual(r['bank'],a.sha256(src+b'\n'+a.bench(change).encode()).hexdigest())
            self.assertEqual((r['compile_exit'],r['simulation_exit'],r['checked'],r['wait_samples']),
                             (0,0,48,96))
            wanted = 0
            if key in a.FIELDS and change in (key,'all'):
                wanted = 48
                self.assertEqual(r['by_order'],dict.fromkeys(a.ORDERS,16))
                self.assertEqual(r['masks'],list(range(16)))
            if key=='address_first_zero' and change in ('all','data'):
                wanted = 1
                self.assertEqual(r['by_order'],{'address_first':1})
                self.assertEqual(r['masks'],[0])
            self.assertEqual(r['violations'],wanted)
