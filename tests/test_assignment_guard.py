import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.phase_iii import lexical_challenge as lc, suite


class AssignmentTest(TestCase):
    def test_literal_differential(self):
        rows = [json.loads(s) for s in (lc.ROOT/'lexical.jsonl').read_text().splitlines()]
        self.assertEqual(lc.review(rows),dict(pairs=72,divergences=36))
        rows[1]['direct'] = rows[1]['normalized']
        with self.assertRaises(ValueError):
            lc.review(rows)

    def test_unchanged_history(self):
        counts = sum((lc.histories(lc.ROOT/k) for k in (
            'service0','service1','logic-study','scope-study')),lc.Counter())
        self.assertEqual(counts['sessions'],180)
        self.assertEqual(counts['ambiguous_edits']+counts['submissions_flagged'],0)
        self.assertEqual(counts['invalid_flagged'],counts['tests_flagged'])
        self.assertEqual(counts['tests_flagged'],1)

    def test_reject_ambiguous_grammar_before_scoring(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            _,meta,_,guard,replay = suite.bind('logic-study','logic-0-00-1',root/'operator')
            p = root/meta['deliverable']
            self.assertTrue(lc.guard.allowed(b'assign decision = launch ^ ~slow & late;'))
            for n,op in enumerate(('^~','~^')):
                p.write_text(f'assign decision = launch {op}slow & late;')
                for role in ('public','terminal','heldout'):
                    dest = root/(role+str(n))
                    result = guard.grade(p,dest,role)
                    self.assertIsNone(result['reward'])
                    self.assertEqual(result['category'],'invalid_submission')
                    self.assertEqual(result,replay(guard,dest,role,lc.v.sha(p)))
                    (dest/p.name).write_text('invalid')
                    with self.assertRaises(ValueError):
                        replay(guard,dest,role,lc.v.sha(p))
