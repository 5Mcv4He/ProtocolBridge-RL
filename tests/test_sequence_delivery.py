from unittest import TestCase
from research.phase_iii import reduction_study as study


class Shortening(TestCase):
    def test_parent_binding_and_outcomes(self):
        root = study.red.wave.ROOT/'reduce-study'
        rows = list(study.audit(root))
        groups = study.report(rows)
        self.assertEqual(sum(r['success'] for r in rows),6)
        self.assertTrue(all(r['can_delete'] for r in rows if r['success']))
        self.assertEqual(groups['R8']['separates'],0)
        self.assertEqual(groups['R4']['separates'],8)
        self.assertEqual(study.Counter(r['tests'] for r in rows if not r['submitted']),
                         {8:6,7:5,6:1})
        self.assertTrue(all(r['submitted'] or (r['actions']==20 and r['arm'][1]=='8')
                            for r in rows))
        slot = next(s for s in study.red.allocation() if s['arm'][0]=='R')
        raw = study.v.read(root/(slot['trial']+'.json'))
        with self.assertRaises(ValueError):
            study.observe(raw,{'text':'[]'})
