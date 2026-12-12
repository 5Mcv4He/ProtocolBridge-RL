import unittest
from scripts.material_cohort_report_v1 import use_labels
class UseLabels(unittest.TestCase):
    def fixture(self,tests,edits):
        return dict(public_tests=tests,edits=edits,observed_public_pass_to_fail=[],final_known_public_failure=False,final_public_verdict='PASS')
    def test_first_test_is_not_necessarily_first_candidate(self):
        b=self.fixture([dict(verdict='PASS',source_sha256='later',model_receipt_confirmed=True)],[dict(source_sha256='first')])
        self.assertEqual(use_labels(b),['first_tested_candidate_public_pass'])
    def test_repair_requires_changed_source_and_delivered_failure(self):
        a=dict(verdict='FAIL',source_sha256='a',model_receipt_confirmed=False);b=dict(verdict='PASS',source_sha256='b',model_receipt_confirmed=True)
        value=self.fixture([a,b],[dict(source_sha256='a')]);self.assertNotIn('observed_public_fail_to_pass',use_labels(value))
        a['model_receipt_confirmed']=True;self.assertIn('observed_public_fail_to_pass',use_labels(value))
        b['source_sha256']='a';self.assertNotIn('observed_public_fail_to_pass',use_labels(value))
    def test_no_heldout_or_terminal_success_used_to_label_repair(self):
        b=self.fixture([],[]);b.update(final_public_verdict='UNTESTED',terminal_reward=1,heldout_reward=1)
        self.assertEqual(use_labels(b),['final_candidate_not_publicly_tested','no_executed_edit'])
    def test_invalid_source_is_separate_from_untested_and_functional_failure(self):
        b=self.fixture([dict(verdict='INVALID',source_sha256='a',model_receipt_confirmed=True)],[dict(source_sha256='a')]);b['final_public_verdict']='INVALID'
        self.assertEqual(use_labels(b),['final_candidate_rejected_by_source_policy'])
