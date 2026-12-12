"""Offline boundary tests. Synthetic records are never industrial evidence."""
import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from environment.register_backend_v2 import Backend,sha
from environment.register_inputs_v1 import write,derive
from task_families.apb_register_v2.generate import generate
from task_families.apb_register_v2.grade_audit import audit
from task_families.apb_register_v1.verification import config_sv,anchors_sv
from task_families.apb_register_v2.results import simulation_result
from tests.test_register_runtime import C,SEEDS

class AdapterTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.package=self.root/'materials';generate(C,self.package)
  self.inputs=write(C,SEEDS,self.root/'inputs');self.config=self.root/'config.json'
  self.cfg=dict(host='example',ssh_config='/unavailable/ssh',remote_root='/unavailable/jobs',eda_env_script='/unavailable/env.sh',
    apb_vip_root='/unavailable/vip',environment_entry_sha256='0'*64,toolchain={})
  self.config.write_text(json.dumps(self.cfg))
 def tearDown(self):self.tmp.cleanup()
 def backend(self,**kw):
  args=dict(package=self.package,manifest_sha256=sha(self.package/'manifest.json'),config=self.config,inputs=self.inputs,seeds=SEEDS)
  args.update(kw);return Backend(**args)
 def test_role_alias_and_changed_vectors(self):
  with self.assertRaises(ValueError):self.backend(inputs=dict(self.inputs,heldout=self.inputs['terminal']))
  p=Path(self.inputs['public']);v=json.loads(p.read_text());v['vectors'].pop();p.write_text(json.dumps(v))
  with self.assertRaises(ValueError):self.backend()
 def test_invalid_never_deploys(self):
  b=self.backend();src=self.root/'bad.sv';src.write_bytes(b'\xff')
  with patch.object(b.transport,'launch',side_effect=AssertionError('Unexpected EDA')):
   r=b.grade(src,self.root/'invalid','public')
  self.assertIsNone(r['reward']);self.assertEqual(r['category'],'invalid_submission')
  self.assertFalse((self.root/'invalid/deployment.json').exists())
 def test_config_change_before_deploy(self):
  b=self.backend();self.config.write_text(json.dumps(dict(self.cfg,host='other')))
  with patch.object(b.transport,'launch',side_effect=AssertionError('Unexpected EDA')):
   with self.assertRaises(ValueError):b.grade(self.package/'fixtures/reference.sv',self.root/'out','public')
 def test_existing_result_never_restarts(self):
  b=self.backend();out=self.root/'out';out.mkdir();(out/'result.json').write_text('original')
  with patch.object(b.transport,'launch',side_effect=AssertionError('Unexpected EDA')):
   with self.assertRaises(FileExistsError):b.grade(self.package/'fixtures/reference.sv',out,'public')
  self.assertEqual((out/'result.json').read_text(),'original')
 def test_forged_recovery_role_rejected_before_transport(self):
  b=self.backend();out=self.root/'out';out.mkdir();identity=b.identity('terminal','a'*64);identity['role']='public'
  (out/'deployment.json').write_text(json.dumps(dict(request=dict(identity=identity))))
  with patch.object(b.transport,'collect',side_effect=AssertionError('Unexpected remote collection')):
   with self.assertRaises(ValueError):b.collect(out)
 def test_missing_execution_dependency_rejected_before_recovery(self):
  b=self.backend();out=self.root/'out';out.mkdir();src=self.package/'fixtures/reference.sv'
  (out/'candidate.sv').write_bytes(src.read_bytes());identity=b.identity('public',sha(src))
  (out/'deployment.json').write_text(json.dumps(dict(request=dict(identity=identity,files={},module='task_families.apb_register_v2.campaign',args=[]))))
  with patch.object(b.transport,'collect',side_effect=AssertionError('Unexpected collection')):
   with self.assertRaisesRegex(ValueError,'complete dependency'):b.collect(out)
 def test_unqualified_cache_and_control_rejected(self):
  for k,v in [('variant',0),('compile_cache','/elsewhere')]:
   self.config.write_text(json.dumps(dict(self.cfg,**{k:v})))
   with self.assertRaises(ValueError):self.backend()

class GradeAuditTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.d=Path(self.tmp.name);self.input=derive(C,SEEDS)['public']
  self.env='a'*64;self.config='b'*64
  for n,s in [('candidate.sv','synthetic source, not an RTL execution'),('register_config.svh',config_sv(C)),('oracle_anchors.svh',anchors_sv(C))]:
   (self.d/n).write_text(s)
  self.source=sha(self.d/'candidate.sv');base=Path('task_families/apb_register_v2')
  (self.d/'tb.sv').write_bytes((base/'tb.sv.in').read_bytes())
  rows=self.input['vectors'];(self.d/'vectors.txt').write_text(''.join('%d %08x %08x %x\n'%tuple(x) for x in rows))
  self.t=sum(x[0]!=2 for x in rows);self.resets=1+sum(x[0]==2 for x in rows)
  self.log=('Compiler version O-2018.09-SP2_Full64; Runtime version O-2018.09-SP2_Full64;\nUVM-1.1d\n'
    'PB_ORACLE_ANCHORS_OK\nUVM_ERROR : 0\nUVM_FATAL : 0\nPB_REGISTER_DONE checked=%d resets=%d waits=%d\n'
    'PB_REGISTER_COVERAGE observed=34 required=34\nPB_REGISTER_RESET_SAMPLES sampled=%d\n')%(self.t,self.resets,self.t,8+3*(self.resets-1))
  self.r=dict(source_sha256=self.source,grader_sha256=sha(base/'campaign.py'),input_sha256=sha(self.d/'vectors.txt'),
    contract_sha256=hashlib.sha256(json.dumps(C,sort_keys=True).encode()).hexdigest(),variant=0,compile_exit=0,simulation_exit=0)
  self.r.update(simulation_result(self.log,0,self.t,self.resets,self.t,2));self.persist()
  bindings={n:sha(self.d/n) for n in ('candidate.sv','tb.sv','register_config.svh','oracle_anchors.svh')}
  bindings.update(environment_entry=self.env,configuration=self.config,grader=self.r['grader_sha256'])
  (self.d/'backend.json').write_text(json.dumps(dict(compiled=True,binary_sha256='c'*64,inputs=bindings)))
 def tearDown(self):self.tmp.cleanup()
 def persist(self):
  (self.d/'result.json').write_text(json.dumps(self.r));(self.d/'simulation.log').write_text(self.log)
 def run_audit(self):return audit(self.d,C,self.input,self.source,self.config,self.env)
 def test_complete_record_and_reset_omission(self):
  self.assertEqual(self.run_audit()['projected']['reward'],1)
  self.log='\n'.join(x for x in self.log.splitlines() if not x.startswith('PB_REGISTER_RESET_SAMPLES'))+'\n';self.persist()
  with self.assertRaises(ValueError):self.run_audit()
 def test_null_infrastructure_without_banner(self):
  self.log='License checkout failed\n';self.r.update(reward=None,category='infrastructure_error',verification_complete=False);self.persist()
  r=self.run_audit();self.assertIsNone(r['projected']['reward']);self.assertIsNone(r['toolchain'])
 def test_candidate_and_checker_binding(self):
  for n in ('candidate.sv','tb.sv','vectors.txt'):
   original=(self.d/n).read_bytes();(self.d/n).write_text('tampered')
   with self.assertRaises(ValueError):self.run_audit()
   (self.d/n).write_bytes(original)
 def test_compile_failure_not_functional_rejection(self):
  self.r.update(compile_exit=1,reward=0,category='compile_error',verification_complete=False);self.persist()
  (self.d/'compile.log').write_text('Error-[SE] Syntax error\ncandidate.sv, 4\n')
  self.assertEqual(self.run_audit()['projected']['category'],'compile_error')
  (self.d/'compile.log').write_text('Error-[SE] Syntax error\ntb.sv, 4\n')
  with self.assertRaises(ValueError):self.run_audit()
 def test_missing_execution_cannot_be_pass(self):
  del self.r['compile_exit'];self.persist()
  with self.assertRaises(ValueError):self.run_audit()
 def test_wrong_binary_input_identity(self):
  p=self.d/'backend.json';b=json.loads(p.read_text());b['inputs']['environment_entry']='d'*64;p.write_text(json.dumps(b))
  with self.assertRaises(ValueError):self.run_audit()
if __name__=='__main__':unittest.main()
