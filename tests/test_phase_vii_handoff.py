from collections import Counter
import unittest
from unittest.mock import patch

from research.phase_vii.generalization import handoff as h, handoff_grade as grade
from research.phase_vii.generalization import handoff_cross as cross, handoff_plan as plan
from research.phase_vii.generalization import handoff_tool as tool, handoff_training as tr


class Handoff(unittest.TestCase):
    def test_identical_labels_and_masks(self):
        for arms in (h.training(), tr.generate()[0], tr.generate(balanced=True)[0], cross.generate()):
            a = next(iter(arms.values()))
            for rows in arms.values():
                self.assertEqual([r['answer'] for r in a], [r['answer'] for r in rows])
                self.assertEqual(Counter(r['mask'] for r in rows), {i: len(rows)//4 for i in range(4)})
                self.assertEqual(len(rows), len(set(r['prompt'] for r in rows)))
        linked, crossed = cross.generate().values()
        for x, y in zip(linked, crossed, strict=True):
            self.assertEqual(x['starter'], y['starter'])
            self.assertEqual(sorted(x['prompt'].splitlines()), sorted(y['prompt'].splitlines()))
        self.assertEqual(cross.audit()['crossed']['cells'], 128)
        self.assertEqual(cross.shortcut()['train_exact'], 64)
        self.assertEqual(cross.shortcut()['blind']['exact'], 0)

    def test_matching(self):
        a = list(h.tasks('blind'))
        b = list(h.tasks('camouflage'))
        self.assertEqual([t['id'] for t in a if t['mask']], [t['id'] for t in b])
        for t, u in zip([t for t in a if t['mask']], b, strict=True):
            self.assertEqual(t['clauses'], u['clauses'])
            self.assertNotEqual(t['draft'], u['draft'])
        self.assertEqual(len(plan.material('replica')[1]['test']), 32)
        with self.assertRaises(ValueError):
            plan.plan('matched', '712-sign')
        self.assertEqual(plan.plan('replica', '942-shape', 'abc')['start'], 'balanced-942-shape')

    def test_scope_and_format(self):
        t = next(h.tasks('blind'))
        a, b = h.lines(t['draft'], t['names'])
        y = b+'\n'+a
        self.assertEqual(h.edit(t['draft'], t['names'], y), t['draft'])
        self.assertFalse(grade.scope(t, y, 'edit'))
        self.assertIsNone(h.edit(t['draft'], t['names'], a+a))
        self.assertIsNone(h.edit(t['draft'], t['names'], a+';'+b))
        self.assertTrue(grade.scope(t, t['draft'].replace(' = ', '='), 'full'))
        self.assertFalse(grade.scope(t, t['draft'].replace(a, a[:-1]+', extra=rd;'), 'full'))
        self.assertFalse(grade.scope(t, t['draft'].replace('always', 'never'), 'full'))
        self.assertEqual(grade.unwrap('```sv\n'+y+'\n```'), y)
        self.assertIsNone(tool.patch(t['draft'], t['names'], t['draft']+' '+a, 'full'))

    def test_denominators(self):
        r = [grade.assess('blind', t, 'not verilog', 'full')
             for t in list(h.tasks('blind'))[:2]]
        b = grade.metrics(r)['by']['all']
        self.assertEqual([b['n'], b['materialized'], b['measurable'], b['strict']], [2, 2, 0, 0])
        with self.assertRaises(ValueError):
            grade.metrics(r[:1])
        with self.assertRaises(ValueError):
            grade.metrics([r[0], r[0]])

    def test_public_only(self):
        starts = list(h.tasks('blind'))
        names = starts[0]['names']
        original, one, other, both = [t['draft'] for t in starts[:8:2]]
        def choose(policy, test):
            return tool.choose(both, names, other, one, policy, test)
        with patch.object(h, 'verify', side_effect=AssertionError('Terminal lookup')):
            self.assertEqual(choose('pair', lambda x: x == original), (original, 'ab', 4))
            self.assertEqual(choose('repair', lambda x: False), (other, None, 2))
            self.assertEqual(choose('guard', lambda x: True), (both, 'dd', 1))
            self.assertEqual(choose('raw', lambda x: True), (other, None, 0))
