import json
from unittest import TestCase

from research.phase_iii import component_study, masking_study as study, suite

m = study.m


class InteractionTests(TestCase):
    def test_domains(self):
        cases = list(m.case.cases())
        self.assertEqual(len(cases),18)
        for t in cases:
            sets = component_study.partitions(t.c)
            key = {'001':'interaction','100':'masked','011':'policy_only','101':'sample_only'}[t.goal]
            indices = set()
            for bits in m.case.classes(t.c)[t.goal]:
                self.assertEqual(t.parse(t.encode(bits).encode()),bits)
                indices.add(int(''.join(map(str,bits)),2))
            self.assertEqual(sets[key],indices)
            self.assertTrue(indices)
            for raw in (b'["reset"]',b'["launch","launch"]',b'[1]',b'["unknown"]',b'{}',
                        b'["slow",null]',b'[]'+b' '*255):
                self.assertIsNone(t.parse(raw))

    def test_first_flag_is_not_sufficient(self):
        t = next(k for k in m.case.cases() if k.goal=='100')
        src = t.encode(m.case.classes(t.c)['101'][0])
        with self.assertRaises(ValueError):
            study.grade(t,src,'terminal',dict(source_sha256=m.fingerprint(src),
                evaluation_role='terminal',checked=1,verification_complete=True,reward=1,
                category='pass'))

    def test_no_claim_without_activity(self):
        a,b = [[json.loads(s) for s in (study.ROOT/f'mask-{key}.jsonl').read_text().splitlines()]
               for key in ('census','controls')]
        self.assertEqual(study.check_controls(a,b)['controls'],180)
        a[0]['observed']['observations'] = 1023
        with self.assertRaises(ValueError):
            study.check_controls(a,b)

    def test_equivalence(self):
        rows = list(suite.distinct_goals())
        self.assertEqual(len(rows),18)
        by_goal = {}
        for r in rows:
            by_goal.setdefault(r['acceptance'],set()).add(r['feedback'])
        self.assertEqual(len(by_goal),9)
        self.assertTrue(all(len(x)==2 for x in by_goal.values()))

    def test_complete_pairs(self):
        values = list(study.audit(study.ROOT/'mask-study'))
        self.assertEqual(len(list(suite.choices(('mask-study',)))),36)
        self.assertEqual(sum(study.compare(values)['paired'].values()),36)
        with self.assertRaises(ValueError):
            study.compare(values[:-1])
