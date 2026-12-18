from unittest import TestCase

from research.phase_iv import dram_wire as wire


class Capture(TestCase):
    def test_summary(self):
        self.assertEqual(wire.audit(wire.v.read(wire.ROOT/'dram.json'))['rejected'],2)
        with self.assertRaises(ValueError):
            wire.decode('SvtTestEpilog: Passed\nOVM_WARNING : 0\nOVM_ERROR : 0\nOVM_FATAL : 0\nDRAM_END 0')

    def test_byte_lane_ownership(self):
        for i in range(4):
            for bit in range(32):
                rows = [(0,0,0)]*4
                rows[i] = (0,0,1<<bit)
                self.assertEqual(wire.compare(rows)['mismatch'],[[i,bit//8]])
                rows[i] = (0,1<<(bit//8),1<<bit)
                self.assertEqual(wire.compare(rows),dict(bytes_checked=15,mismatch=[]))
