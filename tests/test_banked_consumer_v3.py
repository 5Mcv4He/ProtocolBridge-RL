import unittest
from pathlib import Path
from environment.material_domains_v3 import load
from environment.native_tools.run_material_v3 import ROOT, sha, unchanged, required_sources, prompt, execution_mode


class BankedConsumer(unittest.TestCase):
    def test_runtime_changes_only_admission_profile_and_version(self):
        old=(ROOT/'environment/native_tools/run_material_v2.py').read_text()
        for a,b in [('material_domains_v2','material_domains_v3'),('run_material_v2','run_material_v3'),
                    ('material-rollout-v2','material-rollout-v3'),('material-study-v2','material-study-v3'),
                    ("admission['runtime_qualification']","admission['runtime']")]:old=old.replace(a,b)
        self.assertEqual(old,(ROOT/'environment/native_tools/run_material_v3.py').read_text())
        from environment.native_tools.run_material_v2 import prompt as original
        self.assertEqual(prompt('bridge.sv'),original('bridge.sv'))

    def test_complete_fixed_dependency_set(self):
        self.assertEqual(load('apb_register_v2').admission_schema,'register-banked-admission-v1')
        required=required_sources('apb_register_v2')
        self.assertIn('environment/register_banked_admission_v1.py',required)
        plan=dict(domain='apb_register_v2',source_files={n:sha(ROOT/n) for n in required})
        self.assertTrue(unchanged(plan))
        del plan['source_files']['verification_components/register_build_v2/bank.py']
        self.assertFalse(unchanged(plan))
        for bad in ('os','arbitrary_task','apb_register_v1',None):
            with self.assertRaises(ValueError):load(bad)

    def test_no_scripted_actions_in_model_trials(self):
        with self.assertRaises(ValueError):execution_mode(dict(mode='model',trials=[dict(mechanism_calls=[])]))
        self.assertEqual(execution_mode(dict(mode='model',trials=[{}])),'model')


if __name__=='__main__':unittest.main()
