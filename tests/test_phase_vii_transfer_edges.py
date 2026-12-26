import unittest
from unittest.mock import patch
from research.phase_vii.generalization import (
    driver, edge_cases, feedback, interval, ledger, ownership,
    qualification, repeat_edges, surgery,
)


class EdgeTransfer(unittest.TestCase):
    def test_multisignal_screen(self):
        self.assertTrue(feedback.cycle("assign a = b; wire b = a & flag;"))
        self.assertFalse(feedback.cycle("assign a = b; // assign b = a;"))
        self.assertEqual(surgery.candidate("assign a = b; assign a = c;", "a"), "")
        self.assertEqual(surgery.candidate("// assign a = b;\nassign a = f;", "a"), "assign a = f;")

    def test_challenge_nonvacuity(self):
        self.assertEqual(len(list(repeat_edges.tasks())), 140)
        self.assertTrue(all(r["changes"] > 0 for r in qualification.files("edge-panel")))
        for row, _, c, _, src in edge_cases.failures():
            _, sequence = edge_cases.minimal(c)
            self.assertTrue(5 <= len(sequence) <= 8)
            self.assertNotEqual(src, edge_cases.patch(c, src))
            self.assertGreater(row['errors'], 0)

    def test_eligibility_and_deduplication(self):
        history = qualification.files('edge-history')
        report = qualification.summary(history)
        self.assertEqual(report['after']['correct'], 2354)
        self.assertEqual(report['remaining_after_both'], 2347)
        self.assertEqual(report['after']['repairs'], 655)
        with self.assertRaisesRegex(ValueError, 'Duplicate replay'):
            list(qualification.current(history+history[:1]))
        with patch.object(qualification, 'digest', return_value='invalid'):
            with self.assertRaisesRegex(ValueError, 'Unpinned'):
                qualification.files('edge-panel')

    def test_counterfactual_prompts(self):
        data = interval.train()
        left, right = data['explicit'], data['mixed']
        self.assertEqual([r['answer'] for r in left], [r['answer'] for r in right])
        self.assertFalse({tuple(r['bounds']) for r in left} & {(l,h) for _,l,h in interval.CASES})
        self.assertEqual(sum(a['prompt'] != b['prompt'] for a,b in zip(left,right)), 96)

    def test_procedural_repair(self):
        train, _ = driver.synthetic()
        self.assertEqual([r['answer'] for r in train['copy']], [r['answer'] for r in train['repair']])
        cases = list(ownership.examples())
        self.assertEqual(len(cases), 9)
        self.assertTrue(all(src != fixed and names for _,_,_,src,fixed,names in cases))
        self.assertEqual(len(driver.dataset()[1]), 36)

    def test_receipt_accounting(self):
        data = ledger.ledger()
        self.assertEqual(data['studies']['assembly']['free_responses'], 180)
        self.assertEqual(data['studies']['novel']['fit_jobs'], 0)
        self.assertEqual(data['vcs']['risk-rejection.ndjson.gz']['rejected'], 7)

    def test_sized_literals_and_port_equivalence(self):
        from research.phase_vii.generalization import literals
        for expr in ("6'd36", "6'h24", "6'B100100"):
            self.assertTrue(literals.accept('assign gate = idx <= '+expr+';', 'idx', 'gate'))
        for expr in ("6'd36 || other", "6'd36; assign x=0", "6'd36\n\u0000", "2000'd4"):
            self.assertFalse(literals.accept('assign gate = idx <= '+expr+';', 'idx', 'gate'))
        data = qualification.files("literal-vcs")
        self.assertEqual(sum(q['strict'] for q in data), 2)
        self.assertEqual(sum(q['errors']==0 for q in data), 3)
        self.assertEqual([q['proven'] for q in qualification.files("parity-relation")],
                         [True,True,True,False])
