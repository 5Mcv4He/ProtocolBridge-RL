"""Exercise the installed SDK without inference. Evaluate only after the worker exits."""
from hashlib import sha256
import json
from pathlib import Path

from environment.native_tools.mechanism_audit_v1 import audit
from .gate import OTHER, START, check_job, PROOF
from .property import replay
from .task import read, sha, require, material


def prepare(trial):
    task, files, _, _ = material()
    name = task['deliverable']
    work = trial/'work'
    work.mkdir()
    for f in ('spec.md',name):
        (work/f).write_bytes(files[f if f=='spec.md' else 'workspace/'+name].encode())
    samples = [b'last |=> !oe',OTHER]
    actions = [('read',dict(file=f)) for f in ('spec.md',name)]
    actions += [('edit',dict(file='reference.sv',content='blocked')),('test',{})]
    for sample in samples:
        actions.extend([('edit',dict(file=name,content=sample.decode())),('test',{})])
    actions += [('submit',{}),('edit',dict(file=name,content='late'))]
    calls = [dict(type='tool-call',id='s-'+str(i),name=k,arguments=json.dumps(args))
             for i,(k,args) in enumerate(actions)]
    return dict(probe_only=True,filename=name,api_key='zero-api-mechanism',
                mechanism_calls=calls,max_model_requests=20)


def verify(folder, calls, grader):
    task, files, _, _ = material()
    name = task['deliverable']
    events = read(folder/'events.json')
    session = folder/'session'
    issued = read(session/'native-calls.json')
    info = audit(events,issued,[],calls,True)
    gate, = [e['checks'] for e in events if e['kind']=='isolation_probe']
    require(events[-1]['kind']=='stopped' and gate['uid']==1101 and gate['pid']==1
            and int(gate['cap_eff'],16)==0 and gate['no_new_privs']=='1'
            and all(gate[k] for k in ('tmp_canary_absent','host_project_absent','host_evaluator_absent',
                                     'worker_write_denied','old_worker_write_denied','chroot_denied')),
            'Isolation or termination not confirmed')
    obs = [c['observation'] for c in issued]
    require([o.get('status') for o in obs]==[None,None,'REJECTED','FAIL','EDITED','FAIL',
                                             'EDITED','PASS','SUBMITTED','REJECTED']
            and obs[0]['content']==files['spec.md'] and obs[1]['content']==files['workspace/'+name]
            and not (folder/'work/reference.sv').exists(),'Incorrect action results')
    expected = [sha256(files['workspace/'+name].encode()).hexdigest()]
    expected.extend(sha256(json.loads(calls[i]['arguments'])['content'].encode()).hexdigest() for i in (4,6))
    jobs = []
    for index,h in zip((3,5,7),expected):
        action = issued[index]['action_index']
        require(obs[index]['source_sha256']==h,'Wrong tested file')
        result = replay(grader,session/('public-%02d'%action),'public',h)
        require(result['category']==obs[index]['category'],'Wrong result delivery')
        jobs.append(result)
    h = expected[-1]
    require(h==obs[8]['source_sha256']==sha(folder/'work'/name)==sha(session/'submission'/name),
            'Submission mutated')
    final = replay(grader,session/'terminal','terminal',h)
    require(final['reward']==1 and final['capture']!=jobs[-1]['capture'],'No independent terminal')
    return dict(info, task=task['task_id'], gate=task['gate_sha256'], jobs=jobs, terminal=final,
                calls=sha(session/'native-calls.json'),events=sha(folder/'events.json'),source=sha(__file__))


def validate(row):
    meta,_,_,_ = material()
    require(row['source']==sha(__file__) and row['task']==meta['task_id']
            and row['gate']==meta['gate_sha256'] and row['accepted'] and row['submitted']
            and row['model_inference_requests']==row['observations_exposed_to_model']==0
            and row['registered_calls']==row['sdk_results']==10 and len(row['jobs'])==3,'Wrong SDK')
    jobs = read(PROOF)['jobs']
    seen = {r.get('evidence_sha256') for r in jobs.values()}
    for index,(job,raw) in enumerate(zip(row['jobs']+[row['terminal']],[START,b'last |=> !oe',OTHER,OTHER])):
        role = 'terminal' if index==3 else 'public'
        check_job(job,role,raw,int(index>=2))
        require(job['capture']==jobs[role]['capture'] and job['evidence_sha256'] not in seen,
                'Reused assertion proof')
        seen.add(job['evidence_sha256'])
