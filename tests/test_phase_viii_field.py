"""Pure tests of identity, pairing and score boundaries, no simulator calls."""
from collections import Counter
import json
import unittest
from unittest.mock import patch

from research.phase_vi.assets import pin
from research.phase_viii import field


def copy(t):
    return dict(id=t['id'], text='\n'.join(field.h.lines(t['draft'], t['names'])))


def success(panel, obj, version, src):
    if panel == 'historical':
        return dict(category='pass', scores=[1, 1])
    return dict(category='pass', errors=[0, 0])


class HistoricalPatch(unittest.TestCase):
    def test_lineage_and_public_projection(self):
        archive = field.audit()
        self.assertEqual(json.loads(json.dumps(archive)), archive)
        self.assertEqual(archive['roles'], {'bad': 91, 'good': 37})
        self.assertEqual((archive['objects'], archive['contracts']), (18, 24))
        self.assertEqual((archive['pairs'], archive['questions']), (95, 141))
        public = field.questions()['test']
        self.assertEqual(len(public), 128)
        self.assertEqual(pin(' '.join(q['id'] for q in public)),
                         '9689adb61241a70f1be9834f82856a6c4128bf41a8f3a75254cb87e2601ccf16')
        receipts = Counter()
        for t, q, row in zip(field._cases(), public, archive['rows'], strict=True):
            self.assertEqual(set(q), {'prompt', 'starter', 'id'})
            self.assertEqual(row['prompt'], pin(q['prompt']))
            self.assertTrue(q['prompt'].startswith(t['draft'] + '\n'))
            self.assertEqual(q['starter'], pin(t['draft']))
            self.assertEqual(row['id'], q['id'])
            for p in row['parents']:
                receipts[p['pair'], p['question']] += 1
                self.assertEqual(p['receipts'][int(row['role'] == 'bad')][2], q['starter'])
        self.assertEqual(len(receipts), 141)
        self.assertEqual(set(receipts.values()), {2})

    def test_copy_baseline_uses_original_identity(self):
        keys = {(t['panel'], t['obj'], t['version'], t['starter']): t['role'] for t in field._cases()}

        def frozen(panel, obj, version, src):
            if keys[panel, obj, version, pin(src)] == 'good':
                return success(panel, obj, version, src)
            if panel == 'historical':
                return dict(category='pass/transition_mismatch', scores=[1, 0])
            return dict(category='mismatch', errors=[0, 1])

        answers = list(map(copy, field._cases()))
        with patch.object(field.h, 'verify', side_effect=frozen) as verify:
            with self.assertRaises(ValueError):
                field.grade(answers[:-1])
            with self.assertRaises(ValueError):
                field.grade(answers[::-1])
            verify.assert_not_called()
            grade = field.grade(answers)
        self.assertEqual(verify.call_count, 128)
        data = field.summarize([dict(grade=grade)])
        self.assertEqual(len(data['objects']), 18)
        self.assertEqual(set(data['panels']), {'historical', 'blind', 'replica'})
        for key, expected in dict(n=128, measured=128, strict=37, fixed=0, preserved=37,
                                  damaged=91, clean=37, regressed=0).items():
            self.assertEqual(data['total'][key], expected)
            self.assertEqual(sum(c[key] for c in data['panels'].values()), expected)
        grade['rows'][0]['starter'] = 'changed'
        with self.assertRaises(ValueError):
            field.summarize([dict(grade=grade)])

    def test_distinguish_function_scope_and_format(self):
        t = field._cases()[0]
        text = copy(t)['text']
        with patch.object(field.h, 'verify', side_effect=success) as verify:
            for malformed in ('', text + '\nassign other = 0;', t['draft']):
                self.assertEqual(field._assess(t, malformed)['category'], 'format')
            verify.assert_not_called()
            self.assertTrue(field._assess(t, text)['strict'])
            for other in ('```sv\n' + text + '\n```', ' '.join(text.splitlines()),
                          '\n'.join(text.splitlines()[::-1])):
                row = field._assess(t, other)
                self.assertTrue(row['passed'])
                self.assertFalse(row['strict'])

    def test_unavailable_and_inconsistent_grades(self):
        t = next(t for t in field._cases() if t['panel'] == 'historical')
        text = copy(t)['text']
        with patch.object(field.h, 'verify', side_effect=[
                FileNotFoundError(), ValueError('Inconclusive simulation'),
                dict(category='pass', scores=[1]), dict(category='pass', scores=[0, 1])]):
            for expected in ('environment', 'unknown', 'unknown'):
                row = field._assess(t, text)
                self.assertIsNone(row['reward'])
                self.assertEqual(row['category'], expected)
                self.assertFalse(row['measured'])
            with self.assertRaises(ValueError):
                field._assess(t, text)
