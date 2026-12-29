import json
from itertools import product
import unittest
from unittest.mock import patch

from research.phase_viii import shortcut


class BlindBaselines(unittest.TestCase):
    def test_four_input_grounding(self):
        names = ('s', 'a', 'b', 'c')
        table = shortcut._table(('s', 'b && !c', 'a'), names)
        for i, (s, a, b, c) in enumerate(product((0, 1), repeat=4)):
            self.assertEqual((table >> i) & 1, (b and not c) if s else a)
        self.assertEqual(table, shortcut._table(('s', 'b && !c', '!!a'), names))
        with self.assertRaises(ValueError):
            shortcut._signals(('s', 'b && !b', 'a'))

    def test_no_leaked_targets(self):
        expr = ('s', 'a || b', '!c')
        rows = dict(shortcut.guesses((expr, expr)))
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows['copy'][0], expr)
        self.assertEqual(rows['flip_operand_1'][0], ('s', '!a || b', '!c'))
        self.assertEqual(rows['or_to_and_not'][0], ('s', 'a && !b', '!c'))
        for a, b in rows.values():
            self.assertEqual(a, b)

    def test_conflicting_answers_for_shared_draft(self):
        result = shortcut.report()
        self.assertEqual(json.loads(json.dumps(result)), result)
        for panel, n in [('dev', 3), ('reserve', 4), ('exotic', 2)]:
            data = result[panel]
            self.assertEqual(data['trials'], n*8)
            self.assertEqual(data['damaged_gates'], n*8)
            self.assertEqual(data['shared']['pairs'], n)
            self.assertEqual(data['shared']['both_correct_ceiling'], 0)
            self.assertEqual(data['shared']['same_vocabulary']['same_signals'], n*4)
            ceilings = data['ceilings']
            self.assertEqual(ceilings['all']['full_draft']['correct'], 7*n)
            self.assertEqual(ceilings['all']['signals']['correct'], 4*n)
            self.assertEqual(ceilings['double']['full_draft']['correct'], n)
            self.assertEqual(ceilings['single']['full_draft']['correct'], 4*n)
            for name, counts in data['fixed'].items():
                self.assertLessEqual(counts['double'], n)
                self.assertEqual(counts['correct'], counts['clean'] + counts['single'] + counts['double'])
                self.assertLessEqual(counts['repaired_gates'], data['damaged_gates'])
            self.assertEqual(data['fixed']['copy']['correct'], 2*n)
        self.assertEqual(result['reserve']['fixed']['or_to_and_not']['single'], 4)
        self.assertEqual(result['reserve']['fixed']['or_to_and_not']['double'], 1)

    def test_repeated_operand_and_joint_support(self):
        expr = ('s', 'a || !b', '!a && c')
        names = shortcut._signals(expr)
        self.assertEqual(names, ('s', 'a', 'b', 'c'))
        flips = dict(shortcut.guesses((expr, expr)))
        self.assertEqual(flips['flip_operand_4'][0], ('s', 'a || !b', '!a && !c'))
        self.assertEqual(flips['flip_operand_3'][0], ('s', 'a || !b', '!!a && c'))
        table = shortcut._table(expr, names + ('d',))
        for i, (s, a, b, c, _) in enumerate(product((0, 1), repeat=5)):
            self.assertEqual((table >> i) & 1, (a or not b) if s else (not a and c))
        with self.assertRaises(ValueError):
            shortcut._signals(('s', 'a || !a', 'b && c'))

    def test_unseen_target_names_never_enter_lookup_keys(self):
        sample = next(t for t in shortcut.cases('exotic') if t['obj'] == 'pwm'
                      and t['mask'] == 3 and not t['reverse'])
        # Same faulty draft. Both answers use the same syntax with a new signal.
        variants = [dict(sample, version=i, good=sample['good'].replace('request', name)
                         .replace('boost', 'power_' + name)) for i, name in enumerate(('op0', 'op1'))]
        with patch.object(shortcut, 'cases', return_value=variants):
            data = shortcut.audit('synthetic')
        self.assertEqual(data['shared']['expanded_rows']['pwm'], [32, 32])
        self.assertEqual(data['shared']['same_vocabulary']['same_signals'], 0)
        for feature in ('signals', 'shape', 'full_draft'):
            self.assertEqual(data['ceilings']['double'][feature], {'keys': 1, 'correct': 1})
        for score in data['fixed'].values():
            self.assertEqual(score['gates'], 0)
