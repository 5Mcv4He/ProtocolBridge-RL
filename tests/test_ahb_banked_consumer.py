import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from environment.material_domains_v5 import load
from environment.native_tools import run_material_v5 as native
from environment.task_pool_v8 import query
from environment.task_consumer_v6 import profile

class Consumer(unittest.TestCase):
 def test_only_explicit_profile(self):
  p=load('ahb_to_apb_banked_v1');self.assertEqual(p.admission_schema,'ahb-banked-admission-v1')
  self.assertEqual(p.Backend.__module__,'environment.ahb_backend_v1')
  for d in ('ahb_to_apb_v1','a2p_bank_top_word_v1','os'):
   with self.assertRaises(ValueError):load(d)
  self.assertEqual(profile('environment.native_tools.run_material_v5')[-1],5)
 def test_execution_logic_is_preserved_with_versioned_dispatch(self):
  root=Path(__file__).resolve().parents[1];old=(root/'environment/native_tools/run_material_v3.py').read_text();new=(root/'environment/native_tools/run_material_v5.py').read_text()
  for a,b in [('material_domains_v3','material_domains_v5'),('run_material_v3','run_material_v5'),('material-study-v3','material-study-v5'),('material-rollout-v3','material-rollout-v5')]:old=old.replace(a,b)
  self.assertEqual(old,new)
 def test_complete_source_binding(self):
  from environment.ahb_backend_v1 import sha,ROOT
  p=dict(domain='ahb_to_apb_banked_v1',source_files={n:sha(ROOT/n) for n in native.required_sources('ahb_to_apb_banked_v1')})
  self.assertTrue(native.unchanged(p));p['source_files'].pop(next(iter(p['source_files'])))
  self.assertFalse(native.unchanged(p))
 def test_no_consumer_receipt_no_pool_entry(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);a=root/'admission.json';a.write_text(json.dumps(dict(schema='ahb-banked-admission-v1',admitted=True)))
   p=root/'pool.json';p.write_text(json.dumps(dict(schema='qualified-task-pool-index-v8',entries=[dict(admission=str(a),config='unused')])))
   with self.assertRaisesRegex(ValueError,'consumer'):query(p)
