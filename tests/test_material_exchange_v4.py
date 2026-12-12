import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from scripts.generated_exchange_v5 import export
from scripts.material_exchange_v4 import export as corrected_export
from scripts.material_grade_audit_v3 import audit_grade,grade_cost


class CorrectedMaterialExchange(unittest.TestCase):
    def test_dispatch_preserves_historical_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'plan.json'
            for schema,module in [('native-engineering-material-study-v4','scripts.material_exchange_v4'),('native-engineering-material-study-v3','scripts.material_exchange_v3'),('native-engineering-material-study-v2','scripts.material_exchange_v2'),('native-engineering-material-study-v1','scripts.material_exchange_v1'),('native-package-study-v1','scripts.generated_exchange')]:
                p.write_text(json.dumps(dict(schema=schema)))
                with patch(module+'.export',return_value=dict(records=0)) as run:
                    self.assertEqual(export(p,'episode','out'),dict(records=0));run.assert_called_once_with(p,'episode','out')

    def test_mechanism_never_exported_as_model_trajectory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'plan.json';p.write_text(json.dumps(dict(schema='native-engineering-material-study-v4',mode='mechanism',trials=[dict(trial_id='sdk-only')])))
            with self.assertRaisesRegex(ValueError,'model episode'):corrected_export(p,root/'absent',root/'out')
            self.assertFalse((root/'out/training/rollouts.jsonl').exists())

    def test_domain_allowlist_refuses_old_or_unknown_verifier(self):
        for domain in ('apb_register_v1','ahb_to_apb_v1','os',None):
            with self.assertRaises(ValueError):audit_grade('missing','missing',{},'public',domain,'missing')
            with self.assertRaises(ValueError):grade_cost('missing',domain)
