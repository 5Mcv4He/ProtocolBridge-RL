import json
from unittest import TestCase
from research.phase_iii import preservation_study as ps,selection_review, suite


class PreservationTest(TestCase):
    def test_all_starters_and_controls(self):
        rows = [json.loads(s) for s in (ps.ROOT/'keep-controls.jsonl').read_text().splitlines()]
        self.assertEqual(ps.controls(rows)['runs'],552)
        rows[1]['reward'] = None
        with self.assertRaises(ValueError):
            ps.controls(rows)
        cases = ps.bank()
        self.assertEqual(len(cases),46)
        self.assertEqual(sum(item['origin']=='mixed' for item,_,_ in cases.values()),33)
        self.assertEqual(len(list(suite.choices(['keep-study']))),138)

    def test_rank_before_outcomes(self):
        data = list(ps.audit(ps.ROOT/'keep-study'))
        proof = selection_review.report(data)
        self.assertEqual(proof['rank_digest'],
            'a7f591372e1804697f6a497e914fb2b3b3fa06e1992e48cef66ee8a732961d22')
        self.assertEqual(len(proof['strategies']),5)
        with self.assertRaises(ValueError):
            selection_review.report(data[:-1]+[data[0]])
