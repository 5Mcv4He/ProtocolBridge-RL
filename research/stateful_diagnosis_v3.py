"""Check whether inserting an APB write can destroy fault isolation or detection."""
from hashlib import sha256
import json
from pathlib import Path

from environment.activity_feedback_v1 import ShortJob
from scripts.diagnostic_replay_v1 import replay
from task_families.diagnostics_v1.bank import Grader
from task_families.probe_reduction_v1.exhaust import (GOAL, HOME, ROOT, LEGAL, controls, parent, predict,
                                                      read, require, sha, subsequences, expected)

PLAN = HOME/'insertion-plan.json'
REPORT = HOME/'insertion.json'


def contrast(eid):
    z,_,_,deps,src,rows = parent(eid)
    c = z['contract']
    require('registers' in c,'Need an APB register bank')
    devices = LEGAL[1:]+controls(c)
    best = expected(c,rows)['minimum_masks'][0]
    baseline = next(seq for mask,seq in subsequences(rows) if mask==best)

    def measure(seq):
        traces = [predict(c,seq,k) for k in devices]
        return dict(rows=seq,detected=sum(t!=traces[0] for t in traces[1:]),
                    distinct=len(set(traces)),pins=dict(zip(devices,map(list,traces))))

    original = measure(baseline)
    require(original['distinct']==len(devices),'Not diagnostic')
    for i,(address,_,word) in enumerate(baseline):
        for strobe in range(16):
            for value in (0,word,0xffffffff,word^0xffffffff):
                longer = measure(baseline[:i]+[[address,strobe,value]]+baseline[i:])
                if longer['distinct']<original['distinct']:
                    return dict(initial=sha(src),sources=deps,position=i,short=original,inserted=longer)
    raise ValueError('No witness in the search domain')


def design():
    return dict(source=sha(__file__),window=sha(HOME/'window.json'),max_builds=4,max_simulations=4,
                model_starts=0,scope='Adaptive engineering challenge after offline enumeration. '
                'Take one predicted diagnostic collision and one missed defect. Compare both lengths under '
                'the same original public isolate objective, each with a fresh build. No model action or new reward.',
                examples={eid:contrast(eid) for eid in ('av3-e-01','av3-e-07')})


def run(config,out,before=None):
    plan = read(PLAN)
    require(plan==design(),'Different state challenge')
    jobs = []
    for eid,case in plan['examples'].items():
        z,_,_,_,_,_ = parent(eid)
        require(sha(config)==z['config_sha256'],'Wrong environment')
        grader = Grader(z['contract'],GOAL,config,None)
        grader.transport = ShortJob(config)
        for label in ('short','inserted'):
            expected_result = case[label]
            raw = json.dumps(expected_result['rows']).encode()
            directory = out/eid/label
            artifact = directory/'tests.json'
            path = directory/'run'
            if before and not directory.exists():
                before()
                directory.mkdir(parents=True)
                with artifact.open('xb') as f:
                    f.write(raw)
                grader.grade(artifact,path,'public')
            require(artifact.read_bytes()==raw,'Different probe')
            result = replay(grader,path,'public',sha256(raw).hexdigest())
            require(result['verification_complete'] and result['reward']==int(label=='short')
                    and result['distinct_signatures']==expected_result['distinct']
                    and result['detected']==expected_result['detected'],'Incorrect defect partition')
            jobs.append(dict(result,episode=eid,variant=label))
    require(len({j['evidence_sha256'] for j in jobs})==4,'Repeated execution')
    return dict(plan=sha(PLAN),jobs=jobs)
