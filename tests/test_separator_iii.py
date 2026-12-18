import json
from pathlib import Path
import os
from unittest import TestCase,skipUnless
from research.phase_iii import separator_sat as sat


class SeparatorProof(TestCase):
    def test_proof_covers_entire_bank(self):
        raw = Path('experiments/phase-iii/separator-sat.jsonl').read_text()
        records = [json.loads(line) for line in raw.splitlines()]
        self.assertEqual(sat.validate(records)['tasks'],44)
        records[0]['language'] = '0'*64
        with self.assertRaisesRegex(ValueError,'Unbound result'):
            sat.validate(records)

    @skipUnless(os.environ.get('PB_SAT_BIN'),'Optional Yosys')
    def test_reject_incomplete_table_and_stuck_separator(self):
        solver = os.environ['PB_SAT_BIN']
        words,cases = next(sat.catalog.unique())
        body = sat.build(cases[0],words)
        for broken in (sat.build(cases[0],words[1:]),
                       body.replace('assign separated =','assign separated = 0 &')):
            with self.assertRaisesRegex(ValueError,r'\\(?:mismatch|listed)\s+1'):
                sat.solve(solver,broken)
