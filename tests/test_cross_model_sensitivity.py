import unittest

from research.cross_model_sensitivity import bounds


def pairs(rows):
    slots, records = [], {}
    for condition, (base, left, right) in enumerate(rows):
        for service, reward in (('deepseek', left), ('qwen', right)):
            key = f'{condition}-{service}'
            slot = dict(trial=key, condition=condition, repeat=1, task=condition,
                        family='design', base=base, provider=service)
            slots.append(slot)
            records[key] = dict(slot, reviewed=True, reward=reward, submitted=True)
    return slots, records


class SensitivityTests(unittest.TestCase):
    def test_unknown_does_not_cancel_other_side(self):
        for left, right, expected in [(1,None,[0,1]), (None,1,[-1,0]),
                                      (0,None,[-1,0]), (None,0,[0,1]), (None,None,[-1,1])]:
            result = bounds(*pairs([('a',left,right)]))['all_bases']
            self.assertIsNone(result['observed_difference'])
            self.assertEqual(result['possible_difference'], expected)

    def test_equal_weight_per_base(self):
        sample = pairs([('a',1,0),('a',1,0),('b',0,1)])
        result = bounds(*sample)['all_bases']
        self.assertEqual(result['observed_difference'], 0)
        self.assertEqual(result['possible_difference'], [0,0])
        self.assertEqual(result['binary_pairs'], 3)
        self.assertEqual(result['bases'], 2)

    def test_missing_and_interrupted(self):
        slots, records = pairs([('a',0,1),('a',None,1),('b',None,0)])
        records['1-deepseek'].update(reviewed=False, submitted=False)
        result = bounds(slots, records)['all_bases']
        self.assertEqual(result['bases_with_binary'], 1)
        self.assertEqual(result['observed_difference'], -1)
        self.assertEqual(result['possible_difference'], [-0.5,0.25])
        del records['2-qwen']
        with self.assertRaises(ValueError):
            bounds(slots, records)

    def test_reject_partial_wave(self):
        slots, records = pairs([('a',1,0),('b',0,1)])
        for s in slots[:2]:
            s['repeat'] = records[s['trial']]['repeat'] = 2
        with self.assertRaises(ValueError):
            bounds(slots, records)
