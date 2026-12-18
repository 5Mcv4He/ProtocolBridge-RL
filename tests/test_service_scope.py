from unittest import TestCase
from research.phase_iii import scope_study as s


class ScopeTest(TestCase):
    def test_all_sessions(self):
        rows = list(s.audit(s.study.ROOT/'scope-study'))
        groups = [s.summary([r for r in rows if r['arm']==k]) for k in 'ARI']
        self.assertEqual([r['success'] for r in groups],[24,22,22])
        self.assertEqual([r['saw'] for r in groups],[0,17,25])
        self.assertEqual(s.contrast(rows)['RI']['down'],8)
        with self.assertRaises(ValueError):
            s.contrast(rows[:-1]+[rows[0]])

    def test_tampered_edge(self):
        for slot in s.scope.allocation():
            if slot['arm']!='I':
                continue
            doc = s.v.read(s.study.ROOT/'scope-study'/(slot['trial']+'.json'))
            for step in doc['trace']:
                if 'scope' in step['observation']:
                    step['observation']['scope']['edge']['index']+=1
                    with self.assertRaises(ValueError):
                        s.study.analyze(doc)
                    return
        self.fail('No inline observations')
