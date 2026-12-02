import json,tempfile,unittest
from pathlib import Path
from scripts.material_grade_audit import audit_grade,grade_cost
from scripts.material_exchange_v1 import export
from environment.ahb_backend_v1 import sha

class MaterialExchange(unittest.TestCase):
    def test_invalid_ahb_cannot_claim_execution_or_reward(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'candidate.sv').write_text('')
            from task_families.ahb_to_apb_v1.grade import source_policy
            r=dict(evaluation_role='terminal',source_sha256=sha(p/'candidate.sv'),category='invalid_submission',reward=None,reason=source_policy(''))
            (p/'result.json').write_text(json.dumps(r))
            self.assertTrue(audit_grade(p,p,{},'terminal','ahb_to_apb_v1',None))
            r['reward']=1;(p/'result.json').write_text(json.dumps(r))
            with self.assertRaises(ValueError):audit_grade(p,p,{},'terminal','ahb_to_apb_v1',None)
            r['reward']=None;(p/'result.json').write_text(json.dumps(r));(p/'deployment.json').write_text('{}')
            with self.assertRaises(ValueError):audit_grade(p,p,{},'terminal','ahb_to_apb_v1',None)

    def test_mechanism_is_not_model_training_exchange(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);plan=p/'plan.json';plan.write_text(json.dumps(dict(schema='native-engineering-material-study-v1',mode='mechanism',trials=[{}])))
            with self.assertRaises(ValueError):export(plan,p,p/'exchange')

    def test_cost_counts_actual_bounded_runs(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'result.json').write_text(json.dumps(dict(compile=dict(wall_seconds=3),runs=[dict(execution=dict(wall_seconds=2))],wall_seconds=6)))
            r=grade_cost(p,'ahb_to_apb_v1');self.assertEqual((r['compile_attempts'],r['simulation_attempts'],r['simulation_wall_seconds']),(1,1,2))
            with self.assertRaises(ValueError):grade_cost(p,'candidate_module')

    def test_common_export_dispatch_preserves_historical_profile(self):
        from unittest.mock import patch
        from scripts.generated_exchange_v2 import export as unified
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'plan.json'
            for profile,func in [('native-engineering-material-study-v1','scripts.material_exchange_v1.export'),('native-register-material-study-v1','scripts.generated_exchange.export')]:
                p.write_text(json.dumps(dict(schema=profile)))
                with patch(func,return_value={'records':1}) as call:
                    self.assertEqual(unified(p,'episode','out'),{'records':1})
                    call.assert_called_once_with(p,'episode','out')

    def test_current_quality_gate_rejects_held_domain_before_runtime(self):
        from unittest.mock import patch
        from environment.task_consumer_v2 import execute,FILES,ROOT
        from environment.ahb_backend_v1 import sha
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'plan.json';p.write_text(json.dumps(dict(domain='apb_register_v1',quality_gate_sources={n:sha(ROOT/n) for n in FILES})))
            with patch('environment.task_consumer_v2.prior_execute') as call:
                with self.assertRaisesRegex(ValueError,'suspended'):execute(p,Path(t)/'run')
                call.assert_not_called()
