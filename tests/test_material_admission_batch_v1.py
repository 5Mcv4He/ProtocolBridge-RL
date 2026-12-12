import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from environment import material_admission_batch_v1 as m
from task_families.material_batch_v1 import producer
from tests.test_material_batch_v1 import A,R


class AdmissionBatch(unittest.TestCase):
    def fixture(self,root):
        rows=[]
        for domain,c in [('apb_register_v2',R),('ahb_to_apb_v1',A)]:
            p=root/domain;producer(domain).generate(c,p)
            cfg=root/(domain+'-config.json');m.save(cfg,dict(eda_env_script='/trusted/env',apb_vip_root='/trusted/apb',ahb='/trusted/ahb',apb='/trusted/apb'))
            runtime=root/(domain+'-runtime.json');m.save(runtime,dict(qualified=True))
            rows.append(dict(domain=domain,package=str(p),manifest_sha256=m.sha(p/'manifest.json'),config=str(cfg),config_sha256=m.sha(cfg),runtime=str(runtime),runtime_sha256=m.sha(runtime),engineering_change='Bounded test fixture'))
        return dict(schema='material-admission-batch-v1',sources={n:m.sha(m.ROOT/n) for n in m.SOURCES},instances=rows,
                    limits=dict(max_instances=2,max_seconds=3600,commercial_concurrency=1,model_calls=0,prune_completed_builds=False),selection_reason='Mechanism fixture, no actual qualification')

    def test_exact_dependencies_materials_limits(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(m.register,'runtime_check'),patch.object(m.ahb,'runtime_check'):
            p=self.fixture(Path(tmp));m.validate(p)
            for change in ('source','manifest','budget','duplicate','runtime'):
                q=copy.deepcopy(p)
                if change=='source':q['sources'].pop(next(iter(q['sources'])))
                if change=='manifest':q['instances'][0]['manifest_sha256']='0'*64
                if change=='budget':q['limits']['commercial_concurrency']=2
                if change=='duplicate':q['instances'][1]=q['instances'][0]
                if change=='runtime':q['instances'][0]['runtime_sha256']='0'*64
                with self.assertRaises(ValueError,msg=change):m.validate(q)

    def test_domain_deployment_retains_existing_verifier_invocations(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.fixture(Path(tmp))
            for row in p['instances']:
                files,module,args,artifacts,rel=m.deployment(row)
                self.assertIn('environment/durable_job.py',files)
                self.assertEqual(files['materials/manifest.json'],(Path(row['package'])/'manifest.json').read_bytes())
                if row['domain']=='apb_register_v2':
                    self.assertEqual(module,'environment.register_instance_controls_v2')
                    self.assertEqual(args,['materials','controls','config.json','--max-seconds','1800'])
                    self.assertNotIn('input.json',files)
                else:
                    self.assertIn('input.json',files)
                    self.assertEqual(rel,'qualification')

    def test_recovery_rejects_different_source_or_identity_before_remote(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=self.fixture(root);row=p['instances'][0]
            files,module,args,_,_=m.deployment(row);d=root/'execution';d.mkdir();identity=dict(plan='fixed',index=0)
            request=dict(schema='frozen-engineering-job-v1',identity=identity,module=module,args=args,files={n:m.digest(v) for n,v in files.items()})
            m.save(d/'deployment.json',dict(request=request));m.verify_request(d,files,module,args,identity)
            for name in ('source','identity','args'):
                q=copy.deepcopy(request)
                if name=='source':q['files'].pop(next(iter(q['files'])))
                if name=='identity':q['identity']['index']=1
                if name=='args':q['args'].append('--skip')
                m.save(d/'deployment.json',dict(request=q))
                with self.assertRaises(ValueError,msg=name):m.verify_request(d,files,module,args,identity)

    def test_resume_collects_exact_handle_after_observation_failure(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(m.register,'runtime_check'),patch.object(m.ahb,'runtime_check'):
            root=Path(tmp);p=self.fixture(root);p['instances']=p['instances'][:1]
            plan=root/'plan.json';m.save(plan,p);out=root/'runs';d=out/'instance-00';d.mkdir(parents=True)
            identity=dict(role='material_instance_admission',plan_sha256=m.sha(plan),index=0,domain=p['instances'][0]['domain'],manifest_sha256=p['instances'][0]['manifest_sha256'])
            files,module,args,_,_=m.deployment(p['instances'][0]);m.save(d/'deployment.json',dict(request=dict(schema='frozen-engineering-job-v1',identity=identity,module=module,args=args,files={n:m.digest(v) for n,v in files.items()})))
            before=(d/'deployment.json').read_bytes()
            with patch.object(m,'Transport') as transport:
                transport.return_value.collect.side_effect=TimeoutError('observation only')
                with self.assertRaises(TimeoutError):m.run(plan,out)
                transport.return_value.launch.assert_not_called()
                transport.return_value.collect.assert_called_once()
            self.assertEqual((d/'deployment.json').read_bytes(),before)
            self.assertEqual(len(list(d.glob('observation-*.json'))),1)
            self.assertFalse((d/'receipt.json').exists())
