import copy,hashlib,io,json,tarfile,tempfile,unittest
from pathlib import Path
from verification_components.ahb_shared_v1.production import items,SOURCES,ROOT
from environment.ahb_banked_admission_v1 import archive_check,validate
from task_families.ahb_to_apb_v1.generate import generate
from task_families.ahb_to_apb_v1.grade_inputs import one
from task_families.ahb_to_apb_v1.instance_controls import save
from task_families.ahb_to_apb_v1.control_bank import sha

class Admission(unittest.TestCase):
 def prepare(self,root):
  rows=[]
  for i in range(4):
   c=dict(task_id='a2p_admission_test%d_v1'%i,base=4100+4*i,size=16+4*i,transfer_bytes=[4] if i%2 else [1,2,4],delivery='rtl_implementation')
   p=root/('p%d'%i);generate(c,p);inp=root/('i%d.json'%i);save(inp,one(c,'public',101+i))
   rows.append(dict(package=p.name,input=inp.name,manifest_sha256=sha(p/'manifest.json'),input_sha256=sha(inp)))
  return dict(schema='ahb-shared-production-plan-v1',sources={n:sha(ROOT/n) for n in SOURCES},instances=rows,max_seconds=1200)
 def test_four_exact_instances_and_no_unbounded_plan(self):
  with tempfile.TemporaryDirectory() as d:
   p=self.prepare(Path(d));self.assertEqual(len(items(p,d)),4)
   for k,v in [('max_seconds',True),('max_seconds',999999),('sources',{}),('instances',p['instances'][:1])]:
    bad=copy.deepcopy(p);bad[k]=v
    with self.assertRaises(ValueError):items(bad,d)
 def test_path_and_input_binding(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);p=self.prepare(root)
   for name in ('../p0','/tmp/p0','a/b'):
    bad=copy.deepcopy(p);bad['instances'][0]['package']=name
    with self.assertRaises(ValueError):items(bad,d)
   q=root/p['instances'][0]['input'];q.write_text(q.read_text()+' ')
   with self.assertRaises(ValueError):items(p,d)
 def test_archive_bytes_are_required(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/'evidence').mkdir();(root/'evidence/result.json').write_bytes(b'{}')
   with tarfile.open(root/'evidence.tgz','w:gz') as t:
    i=tarfile.TarInfo('result.json');i.size=2;t.addfile(i,io.BytesIO(b'{}'))
   self.assertEqual(archive_check(root),{'result.json'})
   (root/'evidence/result.json').write_bytes(b'[]')
   with self.assertRaises(ValueError):archive_check(root)
 def test_archive_alias_and_duplicate_rejected(self):
  for names in (['../escape'],['x','x']):
   with tempfile.TemporaryDirectory() as d:
    root=Path(d);(root/'evidence').mkdir();(root/'evidence/x').write_bytes(b'x')
    with tarfile.open(root/'evidence.tgz','w:gz') as t:
     for name in names:
      i=tarfile.TarInfo(name);i.size=1;t.addfile(i,io.BytesIO(b'x'))
    with self.assertRaises(ValueError):archive_check(root)
 def test_other_admission_schema_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'bad.json';save(p,dict(schema='ahb-layered-admission-v1',admitted=True))
   with self.assertRaises(ValueError):validate(p,'unused')

 def test_launch_submits_exact_sources_once(self):
  from unittest.mock import patch
  from verification_components.ahb_shared_v1 import job
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);plan=self.prepare(root);planfile=root/'plan.json';save(planfile,plan)
   with patch.object(job,'method_check'),patch.object(job,'runtime_check'),patch.object(job,'Transport') as transport:
    config=root/'config.json';save(config,{})
    method=root/'method.json';save(method,{})
    runtime=root/'runtime.json';save(runtime,{})
    transport.return_value.cfg=dict(eda_env_script='/qualified/env.sh',ahb='/qualified/ahb',apb='/qualified/apb')
    result=job.launch(planfile,config,method,runtime,root/'job')
    self.assertTrue(result['launched']);self.assertFalse(result['admitted'])
    args=transport.return_value.launch.call_args.args
    self.assertEqual(args[1],'verification_components.ahb_shared_v1.production')
    self.assertEqual(args[2],['plan.json','config.json','study'])
    self.assertEqual(json.loads(args[0]['plan.json']),plan)
    self.assertEqual(args[4]['models'],0)
    for name in SOURCES:self.assertEqual(args[0][name],(ROOT/name).read_bytes())
    with self.assertRaises(FileExistsError):job.launch(planfile,config,method,runtime,root/'job')
    self.assertEqual(transport.return_value.launch.call_count,1)
