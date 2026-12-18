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
