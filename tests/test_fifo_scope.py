from copy import deepcopy
from unittest import TestCase

from scripts import activity_pool_v5 as pool
from task_families.fifo_subset_v1 import scope_v2 as scope


class ScopeAttribution(TestCase):
    def test_invalid_goals(self):
        proof = scope.read(scope.PROOF)
        scope.qualify(proof)
        for goal in scope.GOALS:
            z,_,_,_,rows = scope.parent(goal)
            g = object.__new__(scope.Reduction)
            g.initial,g.c,g.goal = rows,z['contract'],goal
            for role in scope.design()['roles']:
                for name,raw,want in scope.old.cases(goal):
                    r = g.rejection(raw,role)
                    if want is None:
                        self.assertEqual(r,proof['scope'][goal+'/'+name][role])
                        self.assertEqual(r['goal'],goal)
                        self.assertIsNone(r['reward'])
                    else:
                        self.assertIsNone(r)
            for role in scope.design()['roles']:
                bad = deepcopy(proof)
                bad['scope'][goal+'/edit'][role]['goal'] = 'other'
                with self.assertRaises(ValueError):
                    scope.qualify(bad)
        bad = deepcopy(proof)
        bad['prior']['detect/edit']['goal'] = 'detect'
        with self.assertRaises(ValueError):
            scope.qualify(bad)

    def test_admitted_sources(self):
        for path in scope.SDK.glob('*.json'):
            meta,deps = scope.eligible(path.stem)
            self.assertIn(str(scope.REVISION.relative_to(scope.ROOT)),deps)
            with self.assertRaises(ValueError):
                pool.resolve(dict(runtime=scope.RUNNER,goal=path.stem,source_files={},
                                  trials=[dict(task_id=meta['task_id'])]))
        self.assertNotIn(scope.old.RUNNER,pool.ENGINES)
