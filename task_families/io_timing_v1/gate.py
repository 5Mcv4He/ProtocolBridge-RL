"""Fresh DC and PT controls. An incomplete comparison cannot qualify as a rejection."""
from hashlib import sha256
import json
from pathlib import Path

from environment.ahb_admission_v1 import write_new
from .jobs import ROOT, HERE, INPUTS, FROZEN, LIB, read, require, sha
from .bank import Grader, replay, GOAL, VERSION

HOME = ROOT/'experiments/activity-v4'
PLAN = HOME/'timing-gate-plan.json'
PROOF = HOME/'timing-gate.json'
SDK = HOME/'timing-sdk.json'


def controls():
    # Independent derivation from board data. No access to the grader's expected table.
    pairs = dict(a=[80+30,300+110], b=[160+60,370+150], y=[40-160,120+200], z=[70-300,190+240])
    for role in ('public','terminal','heldout'):
        yield role,role,json.dumps(pairs).encode(),1
    yield 'reordered','terminal',json.dumps(dict(reversed(list(pairs.items()))),indent=2).encode(),1
    for label,change in [
        ('sign',dict(y=[120,320],z=[230,430])),
        ('setup',dict(z=[-230,429])),('hold',dict(y=[-119,320])),
        ('early',dict(a=[0,410])),('late',dict(b=[220,370])),
        ('swapped',dict(a=pairs['b'],b=pairs['a']))]:
        yield label,'terminal',json.dumps(dict(pairs,**change)).encode(),0
    for label,raw in [('empty',b''),('missing',b'{}'),('duplicate',b'{"a": [10,20],'+json.dumps(pairs).encode()[1:]),
                      ('boolean',json.dumps(dict(pairs,a=[True,410])).encode()),
                      ('inject',json.dumps(dict(pairs,y=['[exit]',320])).encode())]:
        yield label,'public',raw,None


def plan(config):
    paths = [ROOT/n for n in INPUTS]+FROZEN+[HERE/n for n in ('jobs.py','bank.py','gate.py','spec.md')]
    paths += [ROOT/n for n in ('environment/activity_feedback_v1.py','environment/frozen_eda_job_v1.py',
                              'environment/ahb_banked_admission_v1.py')]
    return dict(library=LIB,version=VERSION,config=sha(config),sources={str(n.relative_to(ROOT)):sha(n) for n in paths},
                probe=sha(HOME/'timing-probe-plan.json'),window=sha(HOME/'window.json'),
                expected=[dict(key=k,role=r,source=sha256(raw).hexdigest(),reward=v) for k,r,raw,v in controls()],
                jobs=10,max_seconds_per_job=320,additional_sdk_jobs=3,model_starts=0,
                scope='Teaching library only. Require both known DBR-207 messages, all eight port deltas, '
                      'fixed flop connectivity and no other errors. Reject mismatches. Stop on unexpected verdict.')


def qualify(design,jobs):
    require(len(jobs)==len(design['expected'])==15,'Incomplete gate')
    seen = set()
    for x,r in zip(design['expected'],jobs):
        require(r['source_sha256']==x['source'] and r['evaluation_role']==x['role'] and r['goal']==GOAL
                and r['reward']==x['reward'],'Wrong measurement')
        if x['reward'] is None:
            require(not r['verification_complete'] and r['category']=='invalid_submission'
                    and 'archive' not in r,'Invalid file executed')
            continue
        require(r['verification_complete'] and r['checks']==8 and r['version']==VERSION
                and r['diagnostics']==['DBR-207']*2 and r['period_ns']==dict(public=10,terminal=8,heldout=12)[x['role']]
                and r['category']==('pass' if x['reward'] else 'transaction_mismatch')
                and r['archive'] not in seen,'Failed causal check')
        seen.add(r['archive'])
    require(len(seen)==design['jobs'],'Missing evidence')


def execute(config,folder,before=None):
    design = read(PLAN)
    require(design==plan(config),'Changed qualification')
    grader = Grader(config)
    jobs = []
    for key,role,raw,reward in controls():
        src = folder/(key+'.json')
        path = folder/key
        if before and not path.exists():
            before()
            folder.mkdir(parents=True,exist_ok=True)
            with src.open('xb') as stream:
                stream.write(raw)
            grader.grade(src,path,role)
        require(src.read_bytes()==raw,'Changed source')
        job = replay(grader,path,role,sha(src))
        require(job['reward']==reward,'Unexpected control outcome')
        jobs.append(job)
    qualify(design,jobs)
    return dict(jobs=jobs,plan=sha(PLAN))
