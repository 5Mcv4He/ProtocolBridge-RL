import json
import unittest

from task_families.io_patch_v1 import task, patch
from task_families.io_timing_v1 import bank, jobs
from scripts import activity_pool_v5 as pool


class BudgetCorrections(unittest.TestCase):
    def test_real_failures(self):
        self.assertEqual(patch.plan(), patch.read(patch.PLAN))
        count = []
        for key, table, _ in patch.origins():
            delta = patch.goal(table)
            count.append(len(delta))
            self.assertEqual(jobs.parse(patch.apply(table,b'{}')),table)
            corrected = patch.apply(table,json.dumps(delta).encode())
            self.assertEqual(jobs.parse(corrected), bank.TARGET)
            for name in delta:
                partial = dict(delta)
                del partial[name]
                self.assertNotEqual(jobs.parse(patch.apply(table,json.dumps(partial).encode())),bank.TARGET)
        self.assertEqual(sorted(count),[3,5])

    def test_bad_adjustments(self):
        _, table, _ = next(patch.origins())
        for raw in (b'[]', b'{"a.min":1.1}', b'{"a.min":true}', b'{"a.min":0}', b'{"a.min":1,"a.min":2}',
                    b'{"a.min":3010}',b'{"a.min":"[exit]"}',b'{"y.max":-6000}',b'{"clk":-80}',
                    b'{"a.max":3,"z.min":-11}'+512*b' '):
            with self.assertRaises(ValueError):
                patch.apply(table,raw)

    def test_admitted_entries(self):
        for path in task.SDK.glob('*.json'):
            meta, deps = task.eligible(path.stem)
            expected = patch.read(path)['terminal']
            self.assertEqual(expected['checks'],8)
            self.assertEqual(expected['applied_ps'],bank.TARGET)
            self.assertNotEqual(expected['source_sha256'],expected['expanded_sha256'])
            with self.assertRaises(ValueError):
                pool.resolve(dict(runtime=task.RUNNER,trials=[dict(task_id=meta['task_id'])],
                                  start_condition=meta['condition'],source_files={}))
