import json
from unittest import TestCase

from research.phase_iii import component_study as cs
from research.phase_iii import suite


class ServiceComponents(TestCase):
    def test_opposing_interactions(self):
        counts = [cs.partitions(c) for c in cs.comp.cat.family()]
        self.assertEqual(sum(bool(p['interaction']) for p in counts),3)
        self.assertEqual(sum(bool(p['masked']) for p in counts),3)
        for c,p in zip(cs.comp.cat.family(),counts,strict=True):
            a,b,both = (cs.surfaces(c)[k] for k in cs.comp.FAULTS)
            self.assertTrue(p['sample_only'] and p['policy_only'])
            self.assertEqual((a|b)^both,p['masked']|p['interaction'])
            self.assertFalse(p['masked'] & p['interaction'])

    def test_read_only_bit(self):
        for c in cs.comp.cat.family():
            s = cs.comp.reference(c,'H').encode()
            with self.assertRaises(cs.comp.logic.Invalid):
                cs.comp.parse(c,s,'T')
            with self.assertRaises(cs.comp.logic.Invalid):
                cs.comp.parse(c,b'assign arrived = launch;\n'+s,'H')
            self.assertEqual(cs.comp.errors(c,cs.comp.parse(c,s,'H')),{})

    def test_preflight(self):
        seq = [json.loads(line) for line in (cs.ROOT/'component-controls.jsonl').read_text().splitlines()]
        self.assertEqual(cs.controls(seq)['controls'],216)
        seq[0]['emitted'] = seq[1]['bench']
        with self.assertRaises(ValueError):
            cs.controls(seq)

    def test_cohort(self):
        results = list(cs.audit(cs.ROOT/'component-study'))
        self.assertEqual(len(list(suite.choices(['component-study']))),54)
        self.assertEqual(len(results),108)
        with self.assertRaises(ValueError):
            cs.compare(results[:-1])
