"""Adapter for fresh multi-target grades. No model-controlled paths or commands."""
import json
import re
import shlex
import tempfile
from pathlib import Path

from environment.ahb_banked_admission_v1 import archive_check
from environment.frozen_eda_job_v1 import Transport, save, sha
from task_families.ahb_router_v1.grade import (ROOT,SOURCES,materials,scenario_list,compile_result,
                                              classify,source_policy,read)
from task_families.ahb_router_v1.generate import generate
from task_families.ahb_router_v1.roles import derive
from task_families.router_v3.toolchain import check as check_toolchain, observed

FILES=SOURCES+['environment/durable_job.py']
ADAPTER_FILES=FILES+['environment/ahb_router_backend_v1.py','environment/frozen_eda_job_v1.py',
                     'environment/ahb_banked_admission_v1.py']


def require(value,why):
    if not value:
        raise ValueError(why)


def audit(e,c,value,identity,cfg):
    q=e/'grade'
    r=read(q/'result.json')
    inputs={n:sha(e/n) for n in ('candidate.sv','contract.json','config.json','input.json')}
    for n,text in materials(c,value).items():
        require((q/n).read_text()==text,'Grading material changed')
        inputs[n]=sha(q/n)
    require(r['inputs']==inputs and r['environment_entry_sha256']==cfg['environment_entry_sha256']
            and r['source_sha256']==inputs['candidate.sv']==identity['source_sha256']
            and r['schema']=='routed-grade-v1' and r['evaluation_role']==value['role']
            and r['task_id']==c['task_id'] and r['sources']=={n:sha(ROOT/n) for n in SOURCES},
            'Wrong grade identity')
    comp=r['compile']
    require(comp['log_sha256']==sha(q/'compile.log'),'Changed compile evidence')
    runtime=None
    if comp['exit_code']:
        require(not r['runs'],'Simulation after compile failure')
        v=compile_result((q/'compile.log').read_text(errors='replace'),comp['exit_code'])
    else:
        scenarios=scenario_list(c)
        require(re.fullmatch('[a-f0-9]{64}',r['binary_sha256']) and 0<len(r['runs'])<=len(scenarios),
                'Incomplete build or run')
        for i,row in enumerate(r['runs']):
            phase,pipe,t=scenarios[i]
            label='sim-%d-%d-%d'%(phase,pipe,t)
            path=q/(label+'.log')
            require(row['label']==label and row['execution']['log_sha256']==sha(path),'Changed scenario or log')
            log=path.read_text(errors='replace')
            current=observed(log)
            check_toolchain(current,cfg['toolchain'])
            require(runtime in (None,current),'Runtime drift')
            runtime=current
            v=classify(log,row['execution']['exit_code'],value['suites'][t],phase,pipe,t,len(c['windows']))
            require(row['verdict']==v and (v['reward']==1 or i==len(r['runs'])-1),'Wrong or skipped failure')
        require(v['reward']!=1 or len(r['runs'])==len(scenarios),'Incomplete positive')
    require(all(v[k]==r[k] for k in ('reward','category','verification_complete')),'Grade summary mismatch')
    return dict(status='audited',reward=v['reward'],category=v['category'],
                actual_simulations=len(r['runs']),toolchain=runtime)


class Backend:
    def __init__(self,package,manifest_sha256,config,inputs,seeds):
        self.package=Path(package).resolve()
        self.manifest_sha256=manifest_sha256
        self.contract=read(self.package/'contract.json')
        self.taskdir=self.package
        self.transport=Transport(config)
        self.cfg=self.transport.cfg
        self.config=self.transport.config
        self.config_sha256=self.transport.config_sha256
        self.inputs={k:Path(p).resolve() for k,p in inputs.items()}
        self.input_sha256={k:sha(p) for k,p in self.inputs.items()}
        self.seeds=dict(seeds)
        self.sources={n:sha(ROOT/n) for n in ADAPTER_FILES}
        self.task=dict(task_id=self.contract['task_id'],family='ahb_router_v1',deliverable='bridge.sv')
        self.check()

    def check(self):
        self.transport.check()
        require(not self.cfg.get('compile_cache') and 'variant' not in self.cfg,'Unsupported build mode')
        require(all(Path(self.cfg[k]).is_absolute() for k in ('eda_env_script','ahb','apb')),'Absolute tool locations required')
        require(all(sha(ROOT/n)==h for n,h in self.sources.items()),'Source change')
        with tempfile.TemporaryDirectory() as tmp:
            canonical=generate(self.contract,Path(tmp)/'package')
        p=self.package
        require(sha(p/'manifest.json')==self.manifest_sha256 and read(p/'manifest.json')==canonical
                and all(sha(p/k)==v for k,v in canonical['files'].items()),'Package drift')
        expected=derive(self.contract,self.seeds)
        require(set(self.inputs)==set(expected) and len(set(self.inputs.values()))==3 and
                all(sha(p)==self.input_sha256[k] and read(p)==expected[k] for k,p in self.inputs.items()),
                'Role mismatch')

    def payload(self,out,role):
        files={n:(ROOT/n).read_bytes() for n in FILES}
        files.update({'candidate.sv':(out/'candidate.sv').read_bytes(),
                      'contract.json':(self.package/'contract.json').read_bytes(),
                      'input.json':self.inputs[role].read_bytes(),
                      'config.json':json.dumps({k:self.cfg[k] for k in ('eda_env_script','ahb','apb')},indent=2).encode()})
        identity=dict(domain='ahb_router_v1',role=role,source_sha256=sha(out/'candidate.sv'),
                      package_manifest_sha256=self.manifest_sha256,input_sha256=self.input_sha256[role],
                      config_sha256=self.config_sha256,sources=self.sources)
        return files,identity

    def grade(self,source,out,phase):
        self.check()
        require(phase in self.inputs,'Unknown evaluation role')
        out=Path(out).resolve()
        out.mkdir(parents=True,exist_ok=False)
        (out/'candidate.sv').write_bytes(Path(source).read_bytes())
        files,identity=self.payload(out,phase)
        try:
            reason=source_policy(files['candidate.sv'].decode(),self.contract)
        except UnicodeDecodeError:
            reason='invalid_encoding'
        if reason:
            r=dict(category='invalid_submission',reason=reason,reward=None,verification_complete=False,
                   source_sha256=identity['source_sha256'],evaluation_role=phase)
            save(out/'result.json',r)
            return r
        h=self.transport.remote('sha256sum '+shlex.quote(self.cfg['eda_env_script'])).decode().split()[0]
        require(h==self.cfg['environment_entry_sha256'],'Environment changed')
        mem=self.transport.remote("awk '/^MemAvailable:/{print $2}' /proc/meminfo")
        require(int(mem)>=1024**2,'Insufficient available memory')
        self.transport.launch(files,'task_families.ahb_router_v1.grade',['grade'],out,identity)
        result=self.collect(out)
        require(sha(source)==identity['source_sha256'],'Submission changed')
        return result

    def collect(self,out):
        self.check()
        out=Path(out)
        request=read(out/'deployment.json')['request']
        role=request['identity']['role']
        _,identity=self.payload(out,role)
        e,_,h=self.transport.collect(out,['candidate.sv','contract.json','config.json','input.json','grade'],identity,max_wait=2100)
        checked=self.replay(out,role)
        result=dict(read(e/'grade/result.json'),audit=checked,evidence_sha256=h,
                    package_manifest_sha256=self.manifest_sha256,input_sha256=self.input_sha256[role])
        require(not (out/'result.json').exists() or read(out/'result.json')==result,'Recovery changed result')
        save(out/'result.json',result)
        return result

    def replay(self,out,role):
        import hashlib
        self.check()
        out=Path(out)
        e=out/'evidence'
        files,identity=self.payload(out,role)
        archive=archive_check(out)
        deployment=read(out/'deployment.json')
        request=read(e/'request.json')
        require(request==deployment['request'] and deployment['config_sha256']==self.config_sha256
                and request['module']=='task_families.ahb_router_v1.grade' and request['args']==['grade']
                and request['identity']==identity and request['files']=={k:hashlib.sha256(v).hexdigest() for k,v in files.items()},
                'Deployment identity mismatch')
        for f in ('candidate.sv','contract.json','config.json','input.json'):
            require((e/f).read_bytes()==files[f],'Evidence differs from deployment')
        needed={str(p.relative_to(e)) for p in e.rglob('*') if p.is_file()}
        require(needed<=archive,'Unarchived evidence')
        checked=audit(e,self.contract,read(self.inputs[role]),identity,self.cfg)
        job=read(out/'job.json')
        require(job['status']=='finished' and job['exit_code']==(2 if checked['reward'] is None else 0),
                'Process and semantic status disagree')
        return checked
