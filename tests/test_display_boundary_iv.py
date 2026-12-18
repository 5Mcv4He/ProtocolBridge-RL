"""Protect historic rewards and reject unowned format at the next line."""
from pathlib import Path
from unittest import TestCase,skipUnless
import os
from research.phase_iv import boundary as b,boundary_audit as audit,crosscheck,delivery


class Transition(TestCase):
    def test_audit(self):
        rows = b.v.read(audit.ROOT/'display-review.json')
        bad = audit.audit(rows)
        self.assertEqual(set(bad),{'dpi-4-6-3','dpi-4-5-2'})
        active = [(r,d) for r,d in delivery.observations(['pixel-budget']) if r['trial'] in bad]
        self.assertEqual(len(active),2)
        for row,doc in active:
            self.assertEqual(row['reward'],1)
            self.assertFalse(row['candidate'])
            self.assertIn('line_width_counterexample',row['exclude'])
        rows[-1]['source'] = '0'*64
        with self.assertRaises(ValueError):
            audit.audit(rows)

    def test_old_checks_retained(self):
        for p in b.inventory().values():
            for role in audit.ROLES:
                before = b.transition.score.material(p,role)
                after = b.transition.material(p,role)
                self.assertTrue(after[1].startswith(before[1]))
                self.assertGreater(after[2],before[2])
        self.assertNotEqual(b.Grader.identity(),b.pixel_suite.check.identity())

    @skipUnless(os.environ.get('PB_IV'),'Requires Icarus')
    def test_reexecute(self):
        prefix = Path(os.environ['PB_IV'])
        def stable(rows):
            return [{k:v for k,v in r.items() if k not in ('compile_s','simulation_s')} for r in rows]
        prior = b.v.read(audit.ROOT/'alternate-edges.json')
        names = ('scan-budget','scan-repair','pixel-budget','pixel-repair')
        self.assertEqual(stable(prior),stable(crosscheck.check(prefix,names)))
        self.assertEqual(stable(b.v.read(audit.ROOT/'display-review.json')),stable(audit.replay(prefix)))


class LinkedRepairs(TestCase):
    def test_reviewed_parents_only(self):
        from research.phase_iv import suite, line_repair
        records = list(line_repair.starts())
        self.assertEqual(len(records),6)
        slots = list(suite.index('pixel-line').values())
        self.assertEqual(len(slots),24)
        self.assertEqual({s['parent_trial'] for s in slots if 'parent_trial' in s},
                         {'dpi-4-5-2','dpi-4-6-3'})
        for case,_,text in records:
            self.assertEqual(case['initial'],line_repair.fingerprint(text))
            self.assertEqual({s['arm'] for s in slots if case.items()<=s.items()},set('ABCD'))
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)/'start'
            with self.assertRaises(ValueError):
                line_repair.materialize(dict(slots[0],initial='0'*64),dest)
            with self.assertRaises(ValueError):
                suite.evaluate('pixel-budget','dpi-4-5-2',dest,dest)
