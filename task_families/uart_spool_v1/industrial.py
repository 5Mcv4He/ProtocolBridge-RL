"""Licensed VCS operator binding. The consumer supplies isolated task and role identities."""
import json
from pathlib import Path

from environment.activity_feedback_v1 import ShortJob
from environment.frozen_eda_job_v1 import save,sha
from environment.ahb_banked_admission_v1 import archive_check
from verifier.uart_tx.campaign_v4 import classify_compile
from research.phase_ii.challenge import interpret
from .generate import fingerprint,require,policy
from .oracle import material

JOB='task_families.uart_spool_v1.job'
FILES=('environment/durable_job.py','task_families/uart_spool_v1/job.py')


def read(path):
    return json.loads(path.read_text())


def freeze(transport,info,reuse,role):
    require(role in ('public','terminal','heldout','qualification'),'Unknown execution role')
    require(role=='qualification' or (len(info['vectors'])==1 and not reuse),
            'Build reuse is restricted to fixed controls')
    cfg={k:transport.cfg[k] for k in ('eda_env_script','environment_entry_sha256')}
    cfg.update(info,reuse=reuse)
    return dict(task=info['task'],role=role,source=info['source'],bench=info['bench'],
                vectors=info['vectors'],reuse=reuse),cfg


def invoke(transport,root,info,reuse,role):
    identity,cfg=freeze(transport,info,reuse,role)
    files={k:Path(k).read_bytes() for k in FILES}
    files['config.json']=json.dumps(cfg).encode()
    files['candidate.sv']=(root/'dut.sv').read_bytes()
    files['monitor.sv']=(root/'monitor.sv').read_bytes()
    for i in range(len(info['vectors'])):
        name=f'vectors-{i}'
        files[name]=(root/name).read_bytes()
    if not (root/'deployment.json').exists():
        transport.launch(files,JOB,[],root,identity)
    # Collect an existing durable handle, never start a second simulation after disconnect.
    transport.collect(root,[*files,'grade'],identity,420)
    return verify(transport,root,info,reuse,role)


def verify(transport,root,info,reuse,role):
    identity,cfg=freeze(transport,info,reuse,role)
    evidence=root/'evidence'
    request=read(evidence/'request.json')
    require(read(root/'job.json')['exit_code']==0 and request['module']==JOB and request['args']==[]
            and request['identity']==identity and read(evidence/'config.json')==cfg and
            request==read(root/'deployment.json')['request'],'Different executed job')
    require(archive_check(root)=={str(p.relative_to(evidence)) for p in evidence.rglob('*') if p.is_file()},
            'Unexpected archive')
    for name,h in request['files'].items():
        require(sha(evidence/name)==h,'Changed evidence')
    for k in FILES:
        require(sha(evidence/k)==sha(k),'Worker drift')
    require(sha(evidence/'candidate.sv')==info['source'] and sha(evidence/'monitor.sv')==info['bench']
            and all(sha(evidence/f'vectors-{i}')==h for i,h in enumerate(info['vectors'])),
            'Different schedule or source')
    grade=evidence/'grade'
    rec=read(grade/'run.json')
    for i,b in enumerate(rec['builds']):
        require(b['stdout']==sha(grade/f'build-{i}.log'),'Different compiler log')
    for i,r in enumerate(rec['runs']):
        log=grade/f'sim-{i}.log'
        require(r['stdout']==sha(log) and r['vectors']==info['vectors'][i]
                and r['binary']==rec['builds'][0 if reuse else i]['binary'],'Simulation drift')
        r['observation']=interpret(log.read_text(errors='replace'),info['observations'])
    return rec['builds'],rec['runs']


class Grader:
    def __init__(self,contract,config,seeds):
        require(set(seeds)=={'public','terminal','heldout'} and len(set(seeds.values()))==3
                and all(type(z) is int for z in seeds.values()),'Separate schedules required')
        self.c=contract
        self.seeds=dict(seeds)
        self.transport=ShortJob(config)

    def check(self,source,root,role,execute):
        require(role in self.seeds,'Unknown phase')
        text=source.read_bytes().decode()
        if execute:
            with (root/'dut.sv').open('xb') as copy:
                copy.write(text.encode())
        digest=fingerprint(text)
        result=dict(task_id=self.c.key,source_sha256=digest,evaluation_role=role,
                    reward=None,category='infrastructure_error',verification_complete=False)
        if policy(text):
            require(not (root/'deployment.json').exists(),'Invalid source ran')
            return dict(result,category='invalid_submission')
        tb,vec,n=material(self.c,self.seeds[role])
        info=dict(task=self.c.key,source=digest,bench=fingerprint(tb),observations=n,vectors=[fingerprint(vec)])
        if execute:
            (root/'monitor.sv').write_text(tb)
            (root/'vectors-0').write_text(vec)
        builds,runs=(invoke if execute else verify)(self.transport,root,info,False,role)
        require(len(builds)==1 and len(runs)==int(builds[0]['exit']==0),'Unexpected execution count')
        b=builds[0]
        result.update(compile_exit=b['exit'],compile_seconds=b['seconds'],
                      evidence_sha256=sha(root/'evidence.tgz'),input_sha256=info['vectors'][0])
        if b['exit']:
            log=(root/'evidence/grade/build-0.log').read_text(errors='replace')
            if b['exit'] not in (124,125,137) and classify_compile(log)=='compile_error':
                result.update(reward=0,category='compile_error')
            return result
        run=runs[0]
        result.update(simulation_exit=run['exit'],simulation_seconds=run['seconds'])
        obs=run['observation']
        if not run['exit'] and obs['status']=='pass':
            result.update(category='pass',reward=1,verification_complete=True,checked=n)
        elif not run['exit'] and obs['status']=='counterexample':
            result.update(category='transition_mismatch',reward=0,first_difference=obs)
        return result

    def grade(self,source,out,role):
        out.mkdir(exist_ok=False)
        result=self.check(source,out,role,True)
        require(result['source_sha256']==sha(source),'Source changed')
        save(out/'result.json',result)
        return result

    def replay(self,out,role,h):
        result=read(out/'result.json')
        require(result['source_sha256']==h and result['evaluation_role']==role,'Unrelated grade')
        require(self.check(out/'dut.sv',out,role,False)==result,'Changed grade')
        return result
