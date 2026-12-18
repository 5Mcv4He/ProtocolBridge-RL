import json
from unittest import TestCase
from research.phase_iii import change_sets as cs


class Transitions(TestCase):
    def test_classification(self):
        a = cs.measure({5,11,12},{12,14})
        self.assertEqual((a['target'],a['removed'],a['added'],a['remaining']),(5,2,1,2))
        self.assertTrue(a['cleared'])
        self.assertFalse(a['resolved'])
        self.assertTrue(cs.measure({0},{0})['same'])
        with self.assertRaises(ValueError):
            cs.measure(set(),set())

    def test_wrong_obligation(self):
        for profile in cs.PROFILES:
            row = next(r for r in map(json.loads,(cs.keep.ROOT/'decision-transitions.jsonl')
                       .read_text().splitlines()) if r['profile']==profile and r['pair'])
            doc = cs.v.read(cs.keep.ROOT/profile/(row['trial']+'.json'))
            calculated = cs.observe(profile,doc)
            cs.confirm(calculated,row)
            row['after']['check']['observations'] -= 1
            with self.assertRaises(ValueError):
                cs.confirm(calculated,row)
            row['after']['check']['observations'] += 1
            row['pair']['cleared'] = not row['pair']['cleared']
            with self.assertRaises(ValueError):
                cs.confirm(calculated,row)
