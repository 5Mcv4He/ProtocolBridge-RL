import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from task_families import historical_repair_v1 as material
from environment.history_repair_view_v1 import resolve
from environment.native_tools.run_history_repair_v1 import required_sources,execution_mode


class HistoricalRepair(unittest.TestCase):
    def test_only_public_grade_is_eligible(self):
        for name in ('terminal','reserved-evaluation','../public-01','public-1','public-01/extra',None):
            with self.assertRaises(ValueError):material.witness('missing',name,'missing','missing')

    def test_not_a_different_or_scripted_profile(self):
        with patch.object(material,'read',return_value={'domain':material.DOMAIN,'schema':'native-engineering-material-study-v1','mode':'mechanism'}):
            with self.assertRaises(ValueError):material.witness('missing','public-03','missing','missing')

    def test_repair_identity_is_bounded(self):
        for name in ('../repair_x_v1','task_x','repair_x_v2',None):
            with self.assertRaises(ValueError):material.generate('missing','public-03','missing','missing',name,'missing')

    def test_domain_and_binding_refuse_extra_permissions(self):
        with self.assertRaises(ValueError):resolve({},'apb_register_v2','a','b','c')
        with self.assertRaises(ValueError):resolve({'shell':'anything'},material.DOMAIN,'a','b','c')

    def test_all_runtime_and_witness_mechanisms_are_bound(self):
        names=required_sources(material.DOMAIN)
        for n in ('task_families/historical_repair_v1.py','scripts/check_material_replay.py','scripts/material_grade_audit.py',
                  'environment/history_repair_view_v1.py','environment/history_repair_qualification_v1.py',
                  'environment/history_repair_consumer_v1.py','environment/native_tools/run_history_repair_v1.py'):
            self.assertIn(n,names)

    def test_never_script_model_actions(self):
        with self.assertRaises(ValueError):execution_mode({'mode':'model','trials':[{'mechanism_calls':[]}]})

    def test_exact_material_inventory_is_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'starter';p.mkdir()
            m={'schema':'historical-model-repair-starter-v1','episode':'e','public_run':'public-01','repair_id':'repair_x_v1'}
            (p/'starter.json').write_text(json.dumps(m));(p/'extra').write_text('unapproved')
            def expected(*args):
                out=Path(args[-1]);out.mkdir();(out/'starter.json').write_text(json.dumps(m))
            with patch.object(material,'generate',side_effect=expected):
                with self.assertRaisesRegex(ValueError,'Canonical'):material.validate(p,'a','b')

    def test_no_compile_environment_timeout_or_pass_as_defect_witness(self):
        from types import SimpleNamespace
        plan={'domain':material.DOMAIN,'schema':'native-engineering-material-study-v1','mode':'model',
              'config_sha256':'h','trials':[{'task_id':'base','admission_sha256':'h'}]}
        for category,reward,compile_exit in [('compile_error',0,1),('infrastructure_error',None,0),
                                           ('timeout',0,0),('pass',1,0),('transaction_functional_error',0,1)]:
            grade={'category':category,'reward':reward,'source_sha256':'h','evaluation_role':'public',
                   'compile':{'exit_code':compile_exit}}
            def read(path):return plan if Path(path).name=='freeze.json' else grade
            with patch.object(material,'read',side_effect=read),patch.object(material,'sha',return_value='h'), \
                 patch.object(material,'load',return_value=SimpleNamespace(validate=lambda *a:dict(task_id='base',package='p'))), \
                 patch.object(material,'replay',return_value=dict(accepted=True,scope='completed_runtime')), \
                 patch.object(material,'audit_grade',return_value=True):
                with self.subTest(category=category,compile_exit=compile_exit),self.assertRaises(ValueError):
                    material.witness('episode','public-03','admission','config')
