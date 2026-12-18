"""A receipt for an interrupted public check, with no invented grade or tool time."""
from pathlib import Path
from tempfile import TemporaryDirectory
from . import runtime
from .exchange import v, require, fingerprint, receipt


def replay(data):
    slot,meta = data['slot'],data['task']
    failure = data['interruption']
    require(data['schema']=='public-stop-1' and data['provider']=='deepseek'
            and data['model']=='deepseek-flash' and failure['stage']=='before_dispatch'
            and failure['reason']=='resource_guard' and slot['feedback']=='category'
            and failure['type']=='RuntimeError' and slot['task']==meta['task_id']
            and fingerprint(data['initial']['spec.md'])==slot['spec']
            and fingerprint(data['initial'][meta['deliverable']])==slot['initial']
            and set(data['initial'])=={'spec.md',meta['deliverable']}
            and Path(meta['deliverable']).name==meta['deliverable']
            and meta['deliverable'] not in ('','..','.','spec.md'),'Invalid stop')
    end = data['stop']
    events = data['trace']
    require(end['reason']=='public_infrastructure' and end['submitted'] is False and
            data['terminal']==dict(category='agent_incomplete',reward=None)
            and 'submission' not in data and 'reserved' not in data and
            events[-1]['action_index']==failure['action']==end['actions']
            and events[-1]['observation']['status']=='ENV_ERROR'
            and events[-1]['observation_delivered'] is False
            and end['clock']==sorted(end['clock']), 'Unconfirmed interruption')
    calls = data['calls']
    seen,graded,denied = set(),set(),[]
    usage = []
    def send(i,request,timeout):
        item = calls[i-1]
        msg = item['response']
        require(msg['id'] not in seen and item['request']==v.api.digest(request)
                and msg['model']==data['model'], 'Request mismatch')
        seen.add(msg['id'])
        usage.append(v.api.metering(msg)[2])
        return msg

    def grade(path,dest,role):
        require(role=='public','Unexpected terminal')
        if dest.name==f"public-{failure['action']:02d}":
            denied.append(v.sha(path))
            raise RuntimeError('Recorded refusal before dispatch')
        r = data['public'][dest.name]
        require(r['source_sha256']==v.sha(path) and r['evaluation_role']==role
                and dest.name not in graded,'Wrong receipt')
        graded.add(dest.name)
        return r

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {}
        for name,text in data['initial'].items():
            files[name] = root/name
            files[name].write_bytes(text.encode())
        ticks = iter(end['clock'])
        session = runtime.run(root,meta,files,grade,slot,send,lambda:next(ticks))
        require(v.read(root/'stop.json')==end and next(ticks,None) is None and session.trace==events
                and denied==[events[-1]['observation']['source_sha256']]
                and graded==set(data['public'])==set(data['times'])
                and all(z['role']=='public' and z['seconds']>0 for z in data['times'].values())
                and len(seen)==session.request==len(calls) and session.tests==len(graded)+1,
                'Replay drift')
    counts = dict(starts=1,requests=len(seen),tokens=sum(usage),actions=session.actions,
                  tests=session.tests,submitted=False,source=None,stop=end['reason'],
                  reward=None,category='agent_incomplete',server_models=[data['model']])
    require(counts==data['audit'],'Inconsistent audit')
    return dict(**slot,**counts,dispatched=len(graded),interrupted=True,
                seconds=data['seconds'],grade_seconds=sum(z['seconds'] for z in data['times'].values()))


def project(folder,meta,files,seal):
    from environment.native_tools.package_batch import evidence_files
    d = folder/'session'
    proof = v.read(seal)
    require(proof['files']==evidence_files(folder) and proof['status']=='interruption'
            and proof['guard']=='resource' and proof['scope']==v.read(folder/'plan.json')['scope'],
            'Missing operator review')
    action = proof['action']
    error = v.read(d/f'internal-error-{action:02d}.json')
    require(not (d/f'public-{action:02d}').exists() and
            not any((folder/p).exists() for p in ('reserved','session/submission','session/terminal')),
            'Unexpected grader execution')
    calls = []
    for f in sorted(folder.glob('api-*.json')):
        item = v.read(f)
        msg = item['response']
        require(not any(c['message'].get('reasoning_content') for c in msg['choices']),
                'Unexpected reasoning')
        r = {k:msg[k] for k in ('choices','usage','model','created','system_fingerprint') if k in msg}
        calls.append(dict(request=v.api.digest(item['request']),
                          response=dict(r,id=v.api.digest(msg['id'])),seconds=item['ended']-item['started']))
    data = dict(schema='public-stop-1',provider='deepseek',model='deepseek-flash',
                interruption=dict(stage='before_dispatch',reason='resource_guard',action=action,
                                  type=error['exception_type']),
                token_ids=None,behavior_probabilities=None,exact_weights=None,
                audit=proof['audit'],slot=v.read(folder/'plan.json')['slot'],seal=v.sha(seal),
                task=meta,initial={name:f.read_bytes().decode() for name,f in files.items()},
                calls=calls,trace=v.read(d/'trace.json'),stop=v.read(folder/'stop.json'),
                terminal=receipt(v.read(folder/'terminal.json')),
                public={f.name:receipt(v.read(f/'result.json')) for f in d.glob('public-*')},
                times={f.stem[5:]:v.read(f) for f in folder.glob('time-*.json')},
                seconds=v.read(folder/'elapsed.json')['seconds'])
    require(replay(data)['dispatched']==proof['dispatched_grades'],'Wrong dispatch count')
    return data
