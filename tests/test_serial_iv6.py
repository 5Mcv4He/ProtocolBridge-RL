import copy
import unittest

from research.phase_iv6 import serial_review as sr, serial_bits as sb


class Serial(unittest.TestCase):
    def test_bit_sites(self):
        cases = list(sb.cases())
        self.assertEqual(len(cases),52)
        self.assertEqual(len({src for _,_,_,src,_ in cases}),52)
        for _,mode,key,src,fault in cases:
            trigger,i,want,seen = sb.witness(mode,key,fault)
            self.assertEqual(trigger,'reset' if key=='reset_only' else 'payload')
            self.assertEqual('item_data<=0;' in src,key!='reset_only')
            self.assertEqual(want ^ seen, 1 << (fault[0] if fault else 7))
            self.assertEqual(i==0,key=='reset_only')
        for bad in (-1,8):
            with self.assertRaises(ValueError):
                sb.stuck('byte',bad,1)

    def test_no_masked_or_ambiguous_detection(self):
        records = list(sr.read(sr.ROOT/'serial.jsonl'))
        self.assertEqual(sr.digest(sr.ROOT/'serial.jsonl'),sr.PIN)
        self.assertEqual(sr.digest(sr.ROOT/'serial-bits.jsonl'),sr.BITS)
        self.assertEqual(len(records),53)
        self.assertEqual(len(list(sr.read(sr.ROOT/'serial-bits.jsonl'))),104)
        self.assertEqual(sum(x['original'] is not None for x in records),28)
        self.assertEqual(sum(x['original']=='pass' for x in records),15)
        for case,row in zip(sb.industrial(),records[-7:],strict=True):
            sr.check(row,case)
            broken = copy.deepcopy(row)
            broken['industrial']['first_failure'] = 'unrelated failure'
            with self.assertRaises(ValueError):
                sr.check(broken,case)
            broken = copy.deepcopy(row)
            broken['industrial']['inputs'] = '0'*64
            with self.assertRaises(ValueError):
                sr.check(broken,case)
