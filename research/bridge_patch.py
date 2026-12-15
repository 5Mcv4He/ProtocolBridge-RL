"""Bounded two-output repair derived from a real X2P-001 submission."""
from hashlib import sha256
from itertools import product
from pathlib import Path
import json
import os
import subprocess
import sys
import time

from environment.ahb_admission_v1 import write_new
from scripts.legacy_score_v1 import read, require, sha, suite_check
from task_families.legacy_repair_v1 import handoff as h
from task_families.legacy_repair_v1.grade import release_build, intervals
from research import bridge_idle as idle, bridge_idle_audit, bridge_history_probe as hist, bridge_observer

TASK='x2p_access_release_repair_v1'
BASE=hist.BASE
START=14
ALLOWED=("1'b1","1'b0",'pready','!pready')
SITE="        ACCESS: begin\n          psel    <= 1'b1;\n          penable <= 1'b1;"
SPEC="""# Repair an AXI4-Lite to APB4 bridge

The supplied bridge is a previous submission. A write was followed by
an unexpected extra APB access while the AXI response was blocked.
Repair only the right hand sides of the assignments to psel and penable
at the start of the ACCESS case branch. Each can be 1'b1, 1'b0, pready
or !pready. Keep all other bytes unchanged, including the final newline.
Return the complete bridge.sv. You can use test on the current file.
You must call submit to deliver it. The public pin test exercises waits,
backpressure and reset. Independent final checking includes the original
functional scenarios with inactive AXI payloads free to change.

The full bridge contract follows.

"""


def initial(manifest):
    raw=hist.archived(manifest)[str(START)]
    plan=read(BASE/'sequence-plan.json')
    require(sha256(raw).hexdigest()==plan['sources'][str(START)] and raw.decode().count(SITE)==1,
            'Different historical file')
    return raw


def variants(raw):
    for i,(a,b) in enumerate(product(ALLOWED,repeat=2)):
        new=f'        ACCESS: begin\n          psel    <= {a};\n          penable <= {b};'
        yield str(i),raw.replace(SITE.encode(),new.encode())


def material(manifest,root):
    raw=initial(manifest)
    cases=read(BASE/'sequence-observations.json')
    old=cases['results'][str(START)]
    require(cases['inputs']==sha(BASE/'sequence-plan.json') and old['source']==sha256(raw).hexdigest()
            and old['transaction']==0 and old['cycle']==12 and old['first_violation']=='orphan_apb',
            'Missing initial witness')
    contract=Path('tasks/axil_to_apb4_001/spec.md')
    history=(BASE/'registry/history.jsonl').read_text().splitlines()
    entry=json.loads(history[START-1])
    require(entry['spec']==sha(contract) and entry['reward']==0,'Different parent')
    data={'spec.md':SPEC.encode()+contract.read_bytes(),'bridge.sv':raw}
    meta=dict(task_id=TASK,base_task_id=entry['task'],deliverable='bridge.sv',origin=entry['episode'],
              source=old['source'],witness=old['archive'],public_tests=4)
    files={k:root/k for k in data}
    if not root.exists():
        root.mkdir(parents=True)
        for k,file in files.items():
            with file.open('xb') as stream:
                stream.write(data[k])
        write_new(root/'task.json',meta)
    require(read(root/'task.json')==meta and all(f.read_bytes()==data[k] for k,f in files.items()),
            'Wrong material')
    return meta,files


def pins(src,config,folder,role,launch):
    driver=h.ShortJob(config)
    cfg={k:driver.cfg[k] for k in ('eda_env_script','environment_entry_sha256')}
    files={n:(h.ROOT/n).read_bytes() for n in h.FILES}
    files.update({'bank.sv':src+b'\n'+hist.TB.read_bytes(),'candidate.sv':src,
                  'config.json':json.dumps(cfg,sort_keys=True).encode()})
    identity=dict(role=role,task=TASK,files={n:sha256(data).hexdigest() for n,data in files.items()},
                  observer=sha(bridge_observer.__file__),builder=sha(__file__))
    if launch:
        folder.mkdir(parents=True)
        driver.launch(files,h.JOB,[],folder,identity)
        driver.collect(folder,[*files,'grade'],identity)
    root,job=h.check(folder,h.JOB,files)
    require(read(root/'request.json')['identity']==identity and
            all((root/n).read_bytes()==data for n,data in files.items()),'Wrong pin receipt')
    outcome=bridge_observer.replay((root/'grade/simulation.log').read_text())
    require(not outcome.get('unresolved'),'Missing functional outcome')
    return dict(job,**outcome,role=role,source=identity['files']['candidate.sv'])


def full_grade(context,source,out,role,launch):
    tb=idle.snapshot(context.original,context.snapshot)
    seed=context.seeds[role]
    if launch:
        require(sha(context.legacy)==context.config_hash,'Legacy configuration changed')
        context.guard()
        code="""import sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from verifier.campaign import grade
grade(sys.argv[1],sys.argv[2],public=False,seed=int(sys.argv[3]))
"""
        with (out.parent/'controller.log').open('xb') as log:
            subprocess.run([sys.executable,'-B','-I','-c',code,str(source.resolve()),str(out.resolve()),str(seed)],
                           cwd=context.snapshot,env=dict(PB_CONFIG=str(context.legacy),PATH=os.environ['PATH'],
                           HOME=os.environ['HOME']),check=True,stdout=log,stderr=subprocess.STDOUT,timeout=1600)
    result=read(out/'result.json')
    backend=read(out/'backend.json')
    require(result['source_sha256']==sha(source)==sha(out/'bridge.sv') and
            backend==read(out/'runtime.json') and backend['inputs']==dict(candidate=sha(source),
            **{'tb.sv':tb,'vip.sv':sha(context.original/'verifier/v3/vip.sv')}) and
            not result.get('compile_reused') and result['compile_exit']==0 and not result['public']
            and result['suite_sha256']==sha(out/'cases.json'),'Unmatched new build')
    cases=suite_check(context.original,out,False,seed)
    require(cases==result['cases'] and cases[-1]['reward']==result['reward']==1
            and result['verification_complete'] and len(cases)==22 and result['functional_cross']==
            dict(required=576,observed=576,missing=[]),'Control failed full verification, review task')
    setups=0
    for item in cases:
        log=(out/item['name']/'simulation.log').read_text()
        require(log.count('Compiler version O-2018.09-SP2_Full64; Runtime version O-2018.09-SP2_Full64;')==1,
                'Unexpected simulator version')
        sums,_,errors=bridge_idle_audit.inspect(log)
        require(not errors and sum(sums.values())>=item['scoreboard']['apb'],'Unverified handoff')
        setups+=sum(sums.values())
    if launch:
        release_build(context.legacy,out)
    return dict(cases=len(cases),checked=result['checked'],aborted=result['aborted'],setups=setups,
                cross=result['functional_cross']['observed'],suite=result['suite_sha256'],
                receipt=sha(out/'result.json'),source=sha(source),**intervals(out))


class Patch:
    def __init__(self,manifest,cfg,legacy,original,snapshot,seeds,guard):
        self.valid={body for _,body in variants(initial(manifest))}
        self.config=cfg
        self.legacy=Path(legacy).resolve()
        self.config_hash=sha(self.legacy)
        self.snapshot=Path(snapshot)
        self.original=Path(original)
        self.seeds=seeds
        self.guard=guard
        require(len(self.valid)==16 and set(seeds)=={'public','terminal','heldout'}
                and len(set(seeds.values()))==3 and all(type(v) is int and 0<v<2**31 for v in seeds.values())
                and not {'variant','compile_cache'}&read(self.legacy).keys()
                and sha(hist.TB)==read(BASE/'sequence-plan.json')['bench'],'Unsafe configuration')

    def score(self,source,out,role,launch):
        require(role in self.seeds,'Unknown phase')
        raw=source.read_bytes()
        result=dict(source_sha256=sha256(raw).hexdigest(),evaluation_role=role,task=TASK,
                    verification_complete=False,category='invalid_submission',reward=None)
        if raw in self.valid:
            if launch:
                self.guard()
            receipt=pins(raw,self.config,out/'pins',role,launch)
            result.update(pins=receipt,compile_seconds=receipt['compile_seconds'],
                          simulation_seconds=receipt['simulation_seconds'])
            if receipt['first_violation']:
                result.update(verification_complete=True,reward=0,category='protocol_timing_error')
            else:
                if role!='public':
                    full=full_grade(self,source,out/'full',role,launch)
                    result['independent']=full
                    for key in ('compile_seconds','simulation_seconds'):
                        result[key]+=full[key]
                result.update(verification_complete=True,reward=1,category='pass')
        require(sha(source)==result['source_sha256'],'Candidate drift')
        return result

    def grade(self,source,out,role):
        out=Path(out)
        out.mkdir(parents=True)
        file=out/'bridge.sv'
        file.write_bytes(Path(source).read_bytes())
        result=self.score(file,out,role,True)
        require(sha(source)==result['source_sha256'],'Unmatched submission')
        write_new(out/'result.json',result)
        return result


def replay(grader,path,role,digest):
    file=path/'bridge.sv'
    require(digest==sha(file),'Different source')
    result=grader.score(file,path,role,False)
    require(result==read(path/'result.json'),'Changed observation')
    return result
