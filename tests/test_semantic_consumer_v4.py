import unittest
from unittest.mock import patch
from environment.material_domains_v4 import load
from environment.native_tools.run_material_v4 import prompt,required_sources,execution_mode
from environment.register_semantic_admission_v3 import LANGUAGE,functional_basis
from environment.task_consumer_v5 import profile


class SemanticConsumer(unittest.TestCase):
    def test_language_is_visible_and_old_prompt_preserved(self):
        from environment.native_tools.run_material_v3 import prompt as old
        self.assertEqual(prompt('bridge.sv'),old('bridge.sv')+' '+LANGUAGE)
        self.assertNotIn('bounded RTL submission language',old('bridge.sv'))

    def test_new_backend_is_explicit_not_task_id_dispatch(self):
        p=load('apb_register_v3')
        self.assertEqual(p.Backend.__module__,'environment.register_backend_v3')
        self.assertEqual(p.admission_schema,'register-semantic-admission-v3')
        for bad in ('apb_register_v2','arbitrary.module','apb_register_r1_ro_peers_wait3_v1'):
            with self.assertRaises(ValueError):load(bad)

    def test_source_gate_and_native_dependencies_bound(self):
        rows=required_sources('apb_register_v3')
        for path in ('environment/register_backend_v3.py','verification_components/register_source_v3/policy.py',
                     'verification_components/rtl_interface_v1/ports.py','environment/native_tools/worker_v5.py',
                     'environment/native_tools/controller_v3.py','environment/register_source_acceptance_v3.py'):
            self.assertIn(path,rows)

    def test_consumer_routes_versions_without_relabeling(self):
        for version in (1,2,3,4):
            self.assertEqual(profile('environment.native_tools.run_material_v%d'%version)[-1],version)
        with self.assertRaises(ValueError):profile('environment.register_backend_v3')

    def test_only_known_full_functional_validators_can_supply_basis(self):
        with patch('environment.register_semantic_admission_v3.read',return_value={'schema':'invented'}):
            with self.assertRaises(ValueError):functional_basis('unused','unused')
        with patch('environment.register_semantic_admission_v3.read',return_value={'schema':'register-banked-admission-v1'}),patch('environment.register_semantic_admission_v3.validate_bank',side_effect=ValueError('bad evidence')) as f:
            with self.assertRaises(ValueError):functional_basis('receipt','config')
            f.assert_called_once_with('receipt','config')

    def test_mechanism_calls_cannot_enter_model_mode(self):
        with self.assertRaises(ValueError):execution_mode({'mode':'model','trials':[{'mechanism_calls':[]}]})
        with self.assertRaises(ValueError):execution_mode({'mode':'mechanism','trials':[{'mechanism_calls':[]}]})
