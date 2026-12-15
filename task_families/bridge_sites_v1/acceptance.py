"""Verify that a submitted regression cannot inherit a preceding public PASS."""
from hashlib import sha256
import json

from environment.native_tools.mechanism_audit_v1 import audit
from . import task
from .sites import fixture, sha, require, read


def script(key):
    actions = [('read',dict(file=f)) for f in ('spec.md','bridge.sv')]
    actions.extend([('edit',dict(file='scoreboard.sv',content='blocked')),('test',{}),
                    ('edit',dict(file='bridge.sv',content=fixture(key,True))),('test',{}),
                    ('edit',dict(file='bridge.sv',content=fixture(key))),('submit',{}),
                    ('edit',dict(file='bridge.sv',content='late'))])
    return [dict(type='tool-call',id=f'site-{key}-{i}',name=k,arguments=json.dumps(args))
            for i,(k,args) in enumerate(actions)]


def prepare(trial, key):
    meta, files, _, _ = task.material(key)
    folder = trial/'work'
    folder.mkdir()
    (folder/'spec.md').write_bytes(files['spec.md'].encode())
    (folder/'bridge.sv').write_bytes(files['workspace/bridge.sv'].encode())
    return dict(probe_only=True,filename=meta['deliverable'],api_key='zero-api-mechanism',
                mechanism_calls=script(key),max_model_requests=20)


def verify(folder, calls, grader):
    key = grader.key
    meta, files, _, _ = task.material(key)
    events = read(folder/'events.json')
    session = folder/'session'
    issued = read(session/'native-calls.json')
    require(calls==script(key),'Probe changed')
    info = audit(events,issued,[],calls,True)
    gate, = [e['checks'] for e in events if e['kind']=='isolation_probe']
    require(events[-1]['kind']=='stopped' and gate['uid']==1101 and gate['pid']==1
            and int(gate['cap_eff'],16)==0 and gate['no_new_privs']=='1'
            and all(gate[k] for k in ('tmp_canary_absent','host_project_absent','host_evaluator_absent',
                                     'worker_write_denied','old_worker_write_denied','chroot_denied')),
            'Isolation or termination not confirmed')
    obs = [c['observation'] for c in issued]
    require([o.get('status') for o in obs]==[None,None,'REJECTED','FAIL','EDITED','PASS',
                                             'EDITED','SUBMITTED','REJECTED']
            and obs[0]['content']==files['spec.md'] and obs[1]['content']==files['workspace/bridge.sv']
            and not (folder/'work/scoreboard.sv').exists(),'Incorrect action results')
    jobs = []
    for i,reference in [(3,False),(5,True)]:
        digest = sha256(fixture(key,reference).encode()).hexdigest()
        require(obs[i]['source_sha256']==digest,'Unbound public result')
        path = session/('public-%02d'%issued[i]['action_index'])
        result = task.replay(grader,path,'public',digest)
        require(result['category']==obs[i]['category'],'Feedback mismatch')
        jobs.append(result)
    submitted = sha(session/'submission/bridge.sv')
    require(obs[7]['source_sha256']==submitted==sha(folder/'work/bridge.sv'),'Changed submission')
    final = task.replay(grader,session/'terminal','terminal',submitted)
    row = dict(info, task=meta['task_id'], gate=meta['gate_sha256'], jobs=jobs,terminal=final,
               calls=sha(session/'native-calls.json'),events=sha(folder/'events.json'),source=sha(__file__))
    validate(key,meta,row)
    return row


def validate(key, meta, row):
    bad, good = row['jobs']
    final = row['terminal']
    require(row['accepted'] and row['submitted'] and row['gate']==meta['gate_sha256']
            and row['task']==meta['task_id'] and row['source']==sha(__file__)
            and row['registered_calls']==row['sdk_results']==len(script(key))
            and row['model_inference_requests']==row['observations_exposed_to_model']==0,
            'Different mechanism exercise')
    require(final['source_sha256']==bad['source_sha256']==sha256(fixture(key).encode()).hexdigest()
            and good['source_sha256']==sha256(fixture(key,True).encode()).hexdigest()
            and final['reward']==bad['reward']==0 and good['reward']==1
            and final['evaluation_role']=='terminal' and good['evaluation_role']==bad['evaluation_role']=='public'
            and len({j['handoff']['archive'] for j in [bad,good,final]})==3
            and final['handoff']['bench']!=bad['handoff']['bench']
            and all(j['verification_complete'] and j['handoff']['checked_edges']==100 for j in [bad,good,final]),
            'Unverified submission binding')
