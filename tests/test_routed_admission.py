"""Cheap challenges for the public routed admission and sampling boundaries."""
import tempfile
import unittest
from pathlib import Path

from environment import task_pool_v9 as pool
from environment.ahb_router_admission_v1 import SCHEMA, DOMAIN, validate, sha
from environment.ahb_router_backend_v1 import save
from environment.native_tools.run_material_v6 import execution_mode, unchanged, required_sources, ROOT
from environment.task_consumer_v7 import profile


class RoutedAdmission(unittest.TestCase):
    def test_frozen_sources(self):
        sources = {n:sha(ROOT/n) for n in required_sources(DOMAIN)}
        plan = dict(domain=DOMAIN,source_files=sources)
        self.assertTrue(unchanged(plan))
        for name in ('task_families/ahb_router_v1/checker.py','environment/ahb_router_classification_v1.py',
                     'environment/material_consumer_qualification_v6.py','environment/native_tools/controller_v3.py'):
            digest = sources.pop(name)
            self.assertFalse(unchanged(plan))
            sources[name] = digest

    def test_distinct_domains(self):
        with self.assertRaises(ValueError):
            profile('environment.native_tools.run_material_v6')[0].load('ahb_to_apb_banked_v1')
        self.assertEqual(profile('environment.native_tools.run_material_v5')[-1],5)

    def test_no_scripted_model_trial(self):
        with self.assertRaises(ValueError):
            execution_mode(dict(mode='model',trials=[dict(mechanism_calls=[])]))

    def test_no_sdk_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            save(p/'receipt.json',dict(schema=SCHEMA))
            entry = dict(admission=str(p/'receipt.json'),config='unused')
            save(p/'index.json',dict(schema='qualified-task-pool-index-v9',entries=[entry]))
            with self.assertRaisesRegex(ValueError,'SDK proof required'):
                pool.query(p/'index.json')

    def test_reject_config_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            save(p/'receipt.json',dict(schema=SCHEMA,config_sha256='stale'))
            save(p/'cfg.json',{})
            with self.assertRaisesRegex(ValueError,'Wrong admission'):
                validate(p/'receipt.json',p/'cfg.json')
