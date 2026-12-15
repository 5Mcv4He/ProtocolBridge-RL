import unittest
from copy import deepcopy

from task_families.fifo_identity_v1 import exhaust, task
from scripts import activity_pool_v5 as pool


class IdentityRepair(unittest.TestCase):
    def test_exact_edit_set(self):
        plan = task.read(task.PLAN)
        self.assertEqual(plan, exhaust.plan(plan['episode']))
        self.assertEqual(plan['changes'], 6630)
        self.assertEqual(plan['winners'], [[7,1,34],[12,2,30]])
        _, _, _, src, rows = task.parent(plan['episode'])
        for name, raw, reward in task.cases(plan['episode']):
            if name == 'bool':
                continue
            import json
            self.assertEqual(task.permitted(rows,json.loads(raw)), reward is not None)
        self.assertEqual(src.read_bytes(), next(task.cases(plan['episode']))[1])
        with self.assertRaises(ValueError):
            exhaust.analyze({}, rows, 'PB_CHANGE 0 1 0')

    def test_stale_or_reused_evidence(self):
        cases = task.read(task.RECEIPT)['jobs']
        gate = task.read(task.GATE)
        sweep = task.read(task.REPORT)
        task.qualify(gate, sweep, cases)
        for key,value in [('observed',519167),('unchanged',0),('winners',[]),('simulation_exit',1)]:
            with self.assertRaises(ValueError):
                task.qualify(gate, dict(sweep, **{key:value}), cases)
        for key,value in [('checked',77),('evaluation_role','public'),('source_sha256',cases[0]['source_sha256']),
                          ('evidence_sha256',cases[1]['evidence_sha256'])]:
            other = deepcopy(cases)
            other[2][key] = value
            with self.assertRaises(ValueError):
                task.qualify(gate, sweep, other)

    def test_no_promotion_by_parent(self):
        if task.SDK.exists():
            entry = pool.identity()
            self.assertEqual(entry['start'], 'one_identity')
            self.assertEqual(len(entry['required_faults']),4)
            self.assertEqual(entry['parent_episode'], 'av4-d-02')
            with self.assertRaises(ValueError):
                pool.resolve(dict(trials=[dict(task_id=entry['task_id'])], source_files={}))
