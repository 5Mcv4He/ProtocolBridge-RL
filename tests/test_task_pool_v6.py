import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from environment.task_pool_v6 import query
from environment.task_consumer_v4 import profile


class PoolV6(unittest.TestCase):
    def test_no_runner_module_injection(self):
        for name in ('os','environment.native_tools.worker_v5',None):
            with self.assertRaises(ValueError):profile(name)
        self.assertEqual(profile('environment.native_tools.run_material_v1')[3],1)
        self.assertEqual(profile('environment.native_tools.run_material_v2')[3],2)
        self.assertEqual(profile('environment.native_tools.run_material_v3')[3],3)

    def test_new_admission_alone_cannot_enter_pool(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);a=d/'admission.json';a.write_text(json.dumps({'schema':'register-banked-admission-v1'}))
            p=d/'pool.json';p.write_text(json.dumps(dict(schema='qualified-task-pool-index-v6',entries=[dict(admission=str(a),config='unused')])) )
            with self.assertRaisesRegex(ValueError,'consumer qualification'):query(p)

    def test_suspended_historical_rows_remain_suspended(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);a=d/'old.json';a.write_text('{"schema":"register-layered-admission-v1"}')
            p=d/'pool.json';entry=dict(admission=str(a),config='unused')
            p.write_text(json.dumps(dict(schema='qualified-task-pool-index-v6',entries=[entry])))
            row=dict(task_id='same',status='quality_review_suspended')
            with patch('environment.task_pool_v6.historical_query',return_value=dict(tasks=[],withheld=[row])):
                result=query(p);self.assertEqual(result['count'],0);self.assertEqual(result['withheld'],[row])
                p.write_text(json.dumps(dict(schema='qualified-task-pool-index-v6',entries=[entry,entry])))
                with self.assertRaisesRegex(ValueError,'Duplicate task identity'):query(p)

    def test_new_pool_requires_explicit_schema(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'pool.json';p.write_text('{"schema":"qualified-task-pool-index-v3","entries":[]}')
            with self.assertRaises(ValueError):query(p)
