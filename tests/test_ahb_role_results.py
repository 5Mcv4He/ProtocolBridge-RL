import unittest
from verification_components.ahb_master_v1.run import classify

DONE = 'PB_AHB_ROLE_DONE accepted=6 completed=6 waits=12\n'
SUMMARY = 'UVM_ERROR : 0\nUVM_FATAL : 0\n'

class RoleResults(unittest.TestCase):
    def test_positive_requires_real_activity_and_single_summary(self):
        self.assertTrue(classify(DONE + SUMMARY, 0, 0)['qualified'])
        for text in (SUMMARY, DONE, DONE + SUMMARY * 2, DONE.replace('6 completed', '5 completed') + SUMMARY):
            self.assertFalse(classify(text, 0, 0)['qualified'])

    def test_negative_requires_expected_runtime_error(self):
        for fault, tag in ((1, 'PB_FUNCTION'), (2, 'PB_TIMING'), (3, 'PB_FUNCTION')):
            text = 'UVM_ERROR x [ %s ] bad\n' % tag
            text = text.replace('[ ', '[').replace(' ]', ']')
            text += SUMMARY.replace('ERROR : 0', 'ERROR : 1')
            self.assertTrue(classify(text, 0, fault)['qualified'])
            self.assertFalse(classify(text, 124, fault)['qualified'])
            self.assertFalse(classify(text + 'PB_INFRA', 0, fault)['qualified'])
        self.assertFalse(classify(DONE + SUMMARY, 0, 1)['qualified'])
        self.assertFalse(classify('Error-[syntax]', 1, 1)['qualified'])

    def test_wrong_failure_is_not_detection(self):
        text = 'UVM_ERROR x [PB_FUNCTION] bad\nUVM_ERROR : 1\nUVM_FATAL : 0\n'
        self.assertFalse(classify(text, 0, 2)['qualified'])
        self.assertFalse(classify(text.replace('PB_FUNCTION', 'unrelated'), 0, 1)['qualified'])
        self.assertFalse(classify(text.replace('FATAL : 0', 'FATAL : 1'), 0, 1)['qualified'])
