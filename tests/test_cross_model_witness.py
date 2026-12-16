import json
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.cross_model_witness import (ROOT, WORDS, Grader, bank, check_path, compile_table,
    compare, direct, independent, minimal_pairs, parse, produce, read)
from research.cross_model_witness_session import qualify
from research.bridge_phase.generate import controls


class WitnessTests(unittest.TestCase):
    def test_sources(self):
        sources,tables,info=bank()
        self.assertNotEqual(*sources)
        self.assertEqual(info['relation'],dict(distinguishes=None,pairs=1))
        self.assertEqual([r['original_reward'] for r in info['origins']],[0,None])
        self.assertEqual([r['submitted'] for r in info['origins']],[True,False])
        right=compile_table(json.dumps(controls()['legal']).encode())
        proof=compare(tables[0],right)['distinguishes']
        self.assertEqual(len(proof),2)
        self.assertNotEqual(check_path(tables[0],proof),independent(proof))

    def test_shortest(self):
        sources,tables,_=bank()
        for src,table in zip(sources,tables):
            rules=json.loads(src)
            for w in WORDS:
                self.assertEqual(direct(rules,[w]),independent([w]))
            for trace in product(WORDS,repeat=2):
                self.assertEqual(direct(rules,trace),check_path(table,trace))
            answers=minimal_pairs(table)
            self.assertEqual(len(answers),32)
            for prefix,a,b in answers:
                self.assertIsNone(independent(prefix+[a]))
                self.assertEqual(independent(prefix+[b]),1)
                self.assertEqual(direct(rules,prefix+[a]),1)
                self.assertIsNone(direct(rules,prefix+[b]))

    def test_format(self):
        for src in [b'null',b'{}',b'[]',b'\xff',b'0'*1025,
                    b'{"prefix":[],"prefix":[],"miss":"111000","false_alarm":"110000"}',
                    b'{"prefix":[],"miss":false,"false_alarm":"110000"}',
                    b'{"prefix":[],"miss":"------","false_alarm":"110000"}']:
            with self.assertRaises(ValueError):
                parse(src)

    def test_delivery(self):
        self.assertEqual(qualify(),read(ROOT/'witness-controls.json'))
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/'new'
            produce(root)
            self.assertEqual({p.name for p in root.iterdir()},{'witness.json','spec.md'})
            self.assertNotIn('qwen',(root/'spec.md').read_text().lower())
            self.assertNotIn('deepseek',(root/'spec.md').read_text().lower())
            with self.assertRaises(FileExistsError):
                produce(root)
            with self.assertRaises(ValueError):
                Grader().grade(root/'witness.json',root/'result','unqualified')


class PublicHintTests(unittest.TestCase):
    def test_one_change(self):
        from research.cross_model_phase_hint import assess
        report=assess()
        self.assertEqual(report,read(ROOT/'phase-feedback.json'))
        self.assertFalse(report['alternative_delivered'])
        self.assertEqual(report['model_calls'],0)
        self.assertIsNone(report['rows']['deepseek-early_completion'])
        for row in filter(None,report['rows'].values()):
            self.assertNotEqual(row['actual'],row['alternative'])
            e=row['example']
            self.assertEqual(e['edge'],len(e['samples']))
            self.assertIsNone(independent(e['samples'][:-1]))
            self.assertEqual(independent(e['samples']) is None,e['expected']=='accept')

    def test_legal_checker_no_feedback(self):
        from research.cross_model_phase_hint import first_public
        self.assertIsNone(first_public(json.dumps(controls()['legal']).encode()))
        with self.assertRaises(ValueError):
            first_public(b'{}')
