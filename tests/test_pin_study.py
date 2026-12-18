from pathlib import Path
import unittest
from research.phase_iii import pin_study as pins


class PinStudy(unittest.TestCase):
    def test_evidence(self):
        s = pins.evidence(Path('experiments/phase-iii/pin-study'))
        def by_arm(k):
            return [s['arms'][a]['all'][k] for a in 'ALP']
        self.assertEqual(by_arm('success'),[8,13,13])
        self.assertEqual(by_arm('valid'),[22,23,28])
        self.assertEqual(by_arm('diagnostics'),[0,61,120])
        self.assertEqual(sum(by_arm('tokens')),2148909)
        self.assertEqual(sum(by_arm('cache_tokens')),1826774)
        self.assertEqual(s['paired']['AL']['success']['omit_one_object'],[3,6])
        self.assertEqual(s['paired']['LP']['success']['higher'],6)
        self.assertEqual(s['paired']['LP']['success']['lower'],6)
