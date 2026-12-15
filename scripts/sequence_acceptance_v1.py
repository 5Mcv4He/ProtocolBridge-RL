"""SDK-only challenge for model-derived append and deletion constraints."""
from hashlib import sha256
import json

from environment.native_tools.mechanism_audit_v1 import audit
from task_families.fifo_extension_v1 import task as extend
from task_families.probe_reduction_v1 import task as trim
from task_families.diagnostics_v3.pool import read, sha, require


def cases(key):
    if key in ('collision','distinct'):
        groups,_,_,_ = extend.lineage()
        _,file,seq = groups[key]
        controls = {k:json.dumps(rows).encode() for k,rows,_ in extend.controls(seq)}
        return file.read_bytes(),controls['changed_prefix'],controls['minimum']
    controls = {k:raw for k,raw,_ in trim.cases(key)}
    return controls['long'],controls['reverse'],controls['short']


def script(key):
    _,invalid,valid = cases(key)
    actions = [('read',dict(file=f)) for f in ('spec.md','tests.json')]
    actions.extend([('edit',dict(file='spec.md',content='blocked')),('test',{})])
    for source in (invalid,valid):
        actions.extend([('edit',dict(file='tests.json',content=source.decode())),('test',{})])
    actions.extend([('submit',{}),('edit',dict(file='tests.json',content='[]'))])
    return [dict(type='tool-call',id=f'check-{key}-{i}',name=k,arguments=json.dumps(args))
            for i,(k,args) in enumerate(actions)]


def runner(key):
    return extend if key in ('collision','distinct') else trim


def prepare(folder,key):
    meta,files,_,_ = runner(key).material(key)
    work = folder/'work'
    work.mkdir()
    (work/'spec.md').write_bytes(files['spec.md'].encode())
    (work/'tests.json').write_bytes(files['workspace/tests.json'].encode())
    return dict(probe_only=True,filename=meta['deliverable'],api_key='zero-api-mechanism',
                mechanism_calls=script(key),max_model_requests=20)


def verify(folder,key,grader):
    engine = runner(key)
    meta,files,_,_ = engine.material(key)
    events = read(folder/'events.json')
    session = folder/'session'
    issued = read(session/'native-calls.json')
    info = audit(events,issued,[],script(key),True)
    gate, = [e['checks'] for e in events if e['kind']=='isolation_probe']
    require(events[-1]['kind']=='stopped' and gate['uid']==1101 and gate['pid']==1
            and int(gate['cap_eff'],16)==0 and gate['no_new_privs']=='1'
            and all(gate[k] for k in ('tmp_canary_absent','host_project_absent','host_evaluator_absent',
                                     'worker_write_denied','old_worker_write_denied','chroot_denied')),
            'Isolation or termination not confirmed')
    obs = [c['observation'] for c in issued]
    require([o.get('status') for o in obs]==[None,None,'REJECTED','FAIL','EDITED','INVALID',
                                             'EDITED','PASS','SUBMITTED','REJECTED']
            and obs[0]['content']==files['spec.md']==(folder/'work/spec.md').read_text()
            and obs[1]['content']==files['workspace/tests.json'],'Unexpected observations')
    results = []
    for i,source in zip((3,5,7),cases(key)):
        digest = sha256(source).hexdigest()
        path = session/('public-%02d'%issued[i]['action_index'])
        result = engine.replay(grader,path,'public',digest)
        require((result['source_sha256'],result['category'])==(obs[i]['source_sha256'],obs[i]['category']),
                'Wrong feedback binding')
        results.append(result)
    final = sha(session/'submission/tests.json')
    require(final==sha(folder/'work/tests.json')==obs[8]['source_sha256']==obs[7]['source_sha256'],
            'Wrong submission')
    results.append(engine.replay(grader,session/'terminal','terminal',final))
    row = dict(info,task=meta['task_id'],gate=meta['gate_sha256'],jobs=results,
               calls=sha(session/'native-calls.json'),events=sha(folder/'events.json'),source=sha(__file__))
    validate(key,meta,row)
    return row


def validate(key,meta,row):
    require(row['accepted'] and row['submitted'] and row['gate']==meta['gate_sha256']
            and row['task']==meta['task_id'] and row['source']==sha(__file__)
            and row['registered_calls']==row['sdk_results']==len(script(key))
            and row['model_inference_requests']==row['observations_exposed_to_model']==0,'Bad mechanism')
    sources = list(cases(key))
    jobs = row['jobs']
    require(len(jobs)==4,'Missing action')
    completed = set()
    for job,role,raw,y in zip(jobs,['public']*3+['terminal'],sources+sources[-1:],[0,None,1,1]):
        require(job['source_sha256']==sha256(raw).hexdigest() and job['reward']==y
                and job['evaluation_role']==role and job['verification_complete']==(y is not None)
                and job['goal']==meta['goal'],'Incorrect result')
        if y is None:
            require(job['category']=='invalid_submission' and 'compile_exit' not in job,'Illegal action scored')
        else:
            require(job['compile_exit']==job['simulation_exit']==0 and job['checked']>0,'Missing activity')
            completed.add(job['evidence_sha256'])
    require(len(completed)==3 and jobs[2]['input_sha256']!=jobs[3]['input_sha256'],'Reused public score')
