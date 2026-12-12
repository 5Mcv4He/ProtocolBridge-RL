import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch,MagicMock
from scripts.material_behavior_v3 import check
class BehaviorProfile(unittest.TestCase):
    def test_explicit_profile_dispatch_and_unknown_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            for n,suffix in [(1,''),(2,'_v2'),(3,'_v3')]:
                (p/'freeze.json').write_text(json.dumps(dict(schema='native-engineering-material-study-v%d'%n)))
                with patch('importlib.import_module') as imp:
                    imp.return_value.check.return_value={'audited':True}
                    self.assertEqual(check(p),{'audited':True});imp.assert_called_once_with('scripts.check_material_replay'+suffix)
            (p/'freeze.json').write_text(json.dumps(dict(schema='unknown')))
            with patch('importlib.import_module') as imp:
                with self.assertRaises(ValueError):check(p)
                imp.assert_not_called()
    def test_cost_keeps_domain_specific_measurement(self):
        from scripts.material_behavior_v3 import grade_cost
        for domain,module in [('apb_register_v2','scripts.material_grade_audit_v2'),('ahb_to_apb_v1','scripts.material_grade_audit')]:
            with patch(module+'.grade_cost',return_value={'measured':True}) as fn:
                self.assertEqual(grade_cost('unused',domain),{'measured':True});fn.assert_called_once_with('unused',domain)
