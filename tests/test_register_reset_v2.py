import json,tempfile,unittest
from pathlib import Path
from task_families.apb_register_v2.generate import generate,inputs,state_output
from task_families.apb_register_v2.campaign import source_policy
from task_families.apb_register_v2.results import simulation_result
from task_families.apb_register_v1.generate import spec,PORTS

C=dict(task_id='apb_register_reset_v1',wait_cycles=2,registers=[
 dict(address=12,reset=0x12345678,write_mask=0xffffffff,access='rw'),
 dict(address=32,reset=0xffff00ff,write_mask=0xffffffff,access='w1c')])
class ResetVersion(unittest.TestCase):
 def test_contract_and_initial_unchanged(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'p';generate(C,p);c,m=inputs(p)
   self.assertEqual(c,C);self.assertEqual((p/'spec.md').read_text(),spec(C))
   self.assertEqual((p/'workspace/bridge.sv').read_text(),PORTS+'assign prdata=0;assign pready=0;assign pslverr=0;\nendmodule\n')
   self.assertEqual(len(m['references']),3)
   self.assertIn('fixtures/bad_ready_in_reset.sv',m['negative_controls'])
 def test_missing_and_modified_dependency_rejected(self):
  for change in ('missing','modified','extra'):
   with self.subTest(change=change),tempfile.TemporaryDirectory() as d:
    p=Path(d)/'p';generate(C,p);q=p/'fixtures/reference_state_output.sv'
    if change=='missing':q.unlink()
    elif change=='modified':q.write_text('bad')
    else:(p/'extra.txt').write_text('extra')
    with self.assertRaises(ValueError):inputs(p)
 def test_rehashed_manifest_does_not_hide_omission(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'p';generate(C,p);q=p/'fixtures/bad_ready_in_reset.sv';q.unlink()
   m=json.loads((p/'manifest.json').read_text());del m['files'][str(q.relative_to(p))]
   (p/'manifest.json').write_text(json.dumps(m))
   with self.assertRaises(ValueError):inputs(p)
 def test_legal_source_all_wait_values(self):
  for wait in range(4):
   c=dict(C,wait_cycles=wait)
   self.assertIsNone(source_policy(state_output(c)))
 def test_reset_activity_required(self):
  log='PB_ORACLE_ANCHORS_OK\nUVM_ERROR : 0\nUVM_FATAL : 0\nPB_REGISTER_DONE checked=5 resets=2 waits=10\nPB_REGISTER_COVERAGE observed=34 required=34\n'
  self.assertIsNone(simulation_result(log,0,5,2,10,2)['reward'])
  self.assertEqual(simulation_result(log+'PB_REGISTER_RESET_SAMPLES sampled=11\n',0,5,2,10,2)['reward'],1)
  self.assertIsNone(simulation_result(log+'PB_REGISTER_RESET_SAMPLES sampled=10\n',0,5,2,10,2)['reward'])
if __name__=='__main__':unittest.main()
