from unittest import TestCase
from research.phase_iv import pixel_wire as p


class Pixel(TestCase):
    def test_active_width(self):
        rows = p.json.loads((p.ROOT/'display.json').read_text())
        self.assertEqual(p.audit(rows)['compared_pixels'],256256)
        rows['outside']['xor'] = [1]
        with self.assertRaises(ValueError):
            p.audit(rows)

    def test_silent_scoreboard_failure(self):
        text = 'matches = 0, mismatches = 1\nUVM_ERROR : 0\nUVM_FATAL : 0\n'
        pairs,report = p.compare(text)
        self.assertEqual(pairs,[(0,1)])
        self.assertEqual(sum(report.values()),0)
        with self.assertRaises(ValueError):
            p.decode('DOTS 0\n')
