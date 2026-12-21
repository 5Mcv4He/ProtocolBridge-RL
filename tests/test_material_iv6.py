from collections import Counter
from unittest import TestCase

from research.phase_iv6 import material


class BusCalibrations(TestCase):
    def test_all_active_templates(self):
        roster = material.cases()
        slots = [s for _,group in material.batches(roster) for s in group]
        self.assertEqual(len({s['trial'] for s in slots}),92)
        self.assertEqual(Counter(s['condition'] for s in slots),{k:2 for k in roster})
        self.assertEqual([s['condition'] for s in slots[:46]],[s['condition'] for s in slots[46:][::-1]])
        self.assertEqual({s['limits']['tests'] for s in slots},{2})
        self.assertEqual({s['kind'] for s in slots[:3]},set(material.RULES))

    def test_false_detection(self):
        roster = material.cases()
        good,bad = list(material.read(material.ROOT/'material-controls.jsonl'))[:2]
        case = roster[good['key']]
        for patch in (dict(category='compile_error'), dict(cause='wrong'), dict(inputs='0'*64),
                      dict(source=good['source']),dict(logs=bad['logs'][:1])):
            with self.assertRaises(ValueError):
                material.check(case,[good,dict(bad,**patch)])
