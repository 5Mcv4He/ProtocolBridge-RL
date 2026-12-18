import json
from unittest import TestCase
from research.phase_iii import receiver,response_edge as edge


class EdgeTest(TestCase):
    def test_completion_is_the_only_authority(self):
        rows = [json.loads(s) for s in (receiver.ROOT/'response-edge.jsonl').read_text().splitlines()]
        self.assertEqual(len(rows),595)
        counts = edge.check(rows)
        self.assertEqual(counts['single opposite counterexample'],66)
        self.assertEqual(counts['multi opposite counterexample'],6)
        self.assertEqual(counts['multi original pass'],10)
        self.assertEqual(counts['single historical 1.0 compile_error'],2)
        bad = next(r for r in rows if r['control'] and r['status']=='counterexample')
        bad['check'] = 'reset'
        with self.assertRaisesRegex(ValueError,'Unrelated'):
            edge.check(rows)

    def test_no_missing_roles(self):
        with self.assertRaises(ValueError):
            edge.check([])
        with self.assertRaises(ValueError):
            edge.modify('unrecognized RTL','early')
