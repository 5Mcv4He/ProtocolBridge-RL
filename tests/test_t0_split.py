"""Regression for the observed target-only deduplication leak, independent of MLX."""
import json
from pathlib import Path
import tempfile
import unittest
from research.phase_t0.audit import digest
from research.phase_t0.data import validate_input_split

class InputSplit(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.train=[dict(spec='audio contract',initial='wrong A',source='correct A',group='audio')]
        self.valid=[dict(spec='audio contract',initial='wrong B',source='correct B',group='audio')]
        self.eval=[dict(spec='another contract',initial='wrong C',source='correct C',group='other',
                        stratum='independent_source')]

    def tearDown(self):self.temp.cleanup()

    def freeze(self):
        files={}
        for name,rows in [('train',self.train),('valid',self.valid),('evaluation',self.eval)]:
            path=self.root/(name+'.jsonl')
            path.write_text(''.join(json.dumps(r)+'\n'for r in rows));files[name]=digest(path.read_bytes())
        (self.root/'manifest.json').write_text(json.dumps(dict(files=files,
             counts=dict(train=1,valid=1,evaluation=1),evaluation=dict(primary_n=1))))

    def test_disjoint(self):
        self.freeze();self.assertEqual(validate_input_split(self.root)['primary_unique_inputs'],1)

    def test_new_answer_does_not_make_seen_problem_independent(self):
        self.eval[0].update(spec=self.train[0]['spec'],initial=self.train[0]['initial'])
        self.freeze()
        with self.assertRaisesRegex(AssertionError,'problem-input leakage'):validate_input_split(self.root)

    def test_validation_problem_is_also_isolated(self):
        self.valid[0].update(spec=self.train[0]['spec'],initial=self.train[0]['initial'])
        self.freeze()
        with self.assertRaisesRegex(AssertionError,'problem-input leakage'):validate_input_split(self.root)

    def test_exact_answer_link_is_rejected(self):
        self.eval[0]['source']=self.train[0]['source'];self.freeze()
        with self.assertRaisesRegex(AssertionError,'target leakage'):validate_input_split(self.root)

    def test_claimed_independent_source_cannot_share_group(self):
        self.eval[0]['group']='audio';self.freeze()
        with self.assertRaisesRegex(AssertionError,'source linkage'):validate_input_split(self.root)

    def test_mutated_frozen_bytes_are_rejected(self):
        self.freeze()
        with (self.root/'evaluation.jsonl').open('a')as f:f.write(' ')
        with self.assertRaises(AssertionError):validate_input_split(self.root)

if __name__=='__main__':unittest.main()
