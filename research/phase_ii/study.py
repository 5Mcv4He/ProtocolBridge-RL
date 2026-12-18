"""Public DeepSeek intervention replay and within-condition diagnostics."""
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from statistics import mean
import json

from research.cross_model_v1.exchange import receipt
from . import intervention as v
from .audit import fingerprint, require, behavior
from .report import buckets, load

ROOT=Path('experiments/phase-ii')


def project(folder, slot, meta, files, audited):
    """Project after trusted operator replay. No reserved observations leave the operator."""
    calls=[]
    for file in sorted(folder.glob('api-*.json')):
        item=v.read(file)
        msg=item['response']
        require(not any(c['message'].get('reasoning_content') for c in msg['choices']),
                'Separate review needed')
        public={k:msg[k] for k in ('model','system_fingerprint','created','choices','usage') if k in msg}
        public['id']=v.api.digest(msg['id'])
        calls.append(dict(request=v.api.digest(item['request']),started=item['started'],
                          seconds=item['ended']-item['started'],response=public))
    record=dict(schema='revision-study-v1', slot=slot,task=meta,provider='deepseek',
                requested='deepseek-flash',exact_weights=None,token_ids=None,
                behavior_probabilities=None,invoice=None,seal=v.sha(folder/'completion.json'),
                requests=calls,trace=v.read(folder/'session/trace.json'),
                stop=v.read(folder/'stop.json'),audit=audited,
                initial={name:path.read_bytes().decode() for name,path in files.items()},
                public={d.name:receipt(v.read(d/'result.json')) for d in (folder/'session').glob('public-*')},
                terminal=receipt(v.read(folder/'terminal.json')),
                grade_times={d.stem:v.read(d) for d in folder.glob('time-*.json')},
                seconds=v.read(folder/'elapsed.json')['seconds'])
    if audited['submitted']:
        record['submission']=(folder/'session/submission'/meta['deliverable']).read_bytes().decode()
    replay(record)
    return record


def replay(data):
    task=data['task']
    slot=data['slot']
    limits=v.arm(task.get('public_tests',4),slot['arm'])
    require(data['schema']=='revision-study-v1' and slot['task']==task['task_id']
            and asdict(limits)==slot['limits'] and data['provider']=='deepseek'
            and data['requested']=='deepseek-flash', 'Wrong treatment')
    events=[]
    tokens=0
    proposed=[]
    requests=data['requests']
    def send(step,body,timeout):
        nonlocal tokens
        q=requests[step-1]
        require(v.api.digest(body)==q['request'],'Request mismatch')
        resp=q['response']
        tokens+=v.api.metering(resp)[2]
        proposed.extend((step,tokens,call['function']['name']) for call in v.api.calls(resp)[0])
        return resp
    def grade(path,dest,role):
        result=data['public'][dest.name]
        require(role=='public' and result['source_sha256']==v.sha(path)
                and result.get('evaluation_role','public')=='public','Public source drift')
        return result
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        paths={}
        for name in ('spec.md',task['deliverable']):
            require(name==Path(name).name,'Unsafe artifact path')
            paths[name]=root/name
            paths[name].write_bytes(data['initial'][name].encode())
        trial=v.start(root,task,paths,grade,limits)
        times=data['stop']['clock']
        require(times==sorted(times),'Clock drift')
        clock=iter(times)
        stop=v.solve(trial,send,lambda:next(clock))
        audit=data['audit']
        require(trial.trace==data['trace'] and trial.request==len(requests)==audit['requests']
                and trial.actions==audit['actions']==data['stop']['actions']
                and trial.tests==audit['tests']==len(data['public'])==data['stop']['tests']
                and stop==audit['stop']==data['stop']['reason'] and next(clock,None) is None
                and audit['tokens']==tokens,'Inconsistent history')
        submitted=trial.submitted
        terminal=data['terminal']
        require(submitted==audit['submitted']==data['stop']['submitted']==('submission' in data)
                and audit['reward']==terminal['reward'] and audit['category']==terminal['category'],
                'Different terminal observation')
        if submitted:
            require(v.sha(trial.out/'submission'/trial.filename)==fingerprint(data['submission'])
                    ==terminal['source_sha256']==audit['source']
                    and terminal.get('evaluation_role','terminal')=='terminal','Changed submission')
        else:
            require(terminal['reward'] is None and terminal['category']=='agent_incomplete','No submission')
    initial=current=fingerprint(data['initial'][task['deliverable']])
    left=limits.tests
    for row,(step,spent,tool) in zip(data['trace'],proposed):
        obs=row['observation']
        event=dict(action=row['action_index'],request=step,tool=tool,tokens=spent,
                   delivered=row['observation_delivered'])
        if not row['executed']:
            event['reason']=obs['reason']
        elif tool=='edit':
            current=fingerprint(row['action']['content'])
        elif tool=='test':
            event['status']=obs['status']
            left-=1
        events.append(dict(event,version=current,left=left))
    require(len(events)==audit['actions'],'Missing events')
    # Returning to previously tested bytes can succeed without a fresh test.
    restored = submitted and any(z.get('status')=='PASS' and z['version']==current
               and any(x['action']>z['action'] and x['version']!=current for x in events)
               for z in events)
    require(sum(t['role']=='public' for t in data['grade_times'].values())==trial.tests
            and len(data['grade_times'])==trial.tests+2*submitted,'Grade timings missing')
    return dict(**slot,**audit,restored_public_pass=restored,**{k:x for k,x in behavior(events,initial,submitted,audit['reward']).items()
                                if k not in audit},seconds=data['seconds'],
                unexecuted_tail=len(proposed)-len(events),
                grade_seconds=sum(z['seconds'] for z in data['grade_times'].values()),
                service_seconds=sum(q['seconds'] for q in requests))


def paired(rows):
    """Difference in means for each factor, and difference of the two differences."""
    cells=buckets(rows,'condition')
    metrics={
        'success':lambda r:r['reward']==1,
        'untested':lambda r:r['submitted_untested'],
        'submitted':lambda r:r['submitted'],
        'repair':lambda r:r['repair_opportunity_chain'],
        'tokens':lambda r:r['tokens'],
        'grade_seconds':lambda r:r['grade_seconds'],
    }
    result={}
    for key,fn in metrics.items():
        effects=[]
        for group in cells.values():
            arms=buckets(group,'arm')
            require(set(arms)==set('ABCD') and len({len(g) for g in arms.values()})==1,
                    'Incomplete or unbalanced block')
            a,b,c,d=[mean(fn(x) for x in arms[label]) for label in 'ABCD']
            effects.append(((b-a+d-c)/2,(c-a+d-b)/2,d-c-b+a))
        result[key]=dict(zip(('tests','status','interaction'),map(mean,zip(*effects))))
    return result


def review(root):
    study=v.read(root/'design.json')
    from .repairs import inventory
    from .design import blocks
    require(study['engine']==v.sha(v.__file__), 'Different engine version')
    if study['cohort']=='pilot':
        sources={item['condition']:item for _,item in inventory()}
        require(len(study['plan_order'])==8,'Unexpected pilot size')
    else:
        from .extension import composition,assignment
        cohort=study['cohort']
        rows=list(composition()) if cohort=='spool' else load()[0]
        sources={row['condition']:row for row in rows}
        expected=blocks(rows) if cohort=='block1' else assignment(cohort,rows)
        require(expected==study['plan_order'],'Changed assignment')
    rows=[]
    ids=set()
    for slot in study['plan_order']:
        require(Path(slot['trial']).name==slot['trial'], 'Unsafe trial key')
        path=root/(slot['trial']+'.json')
        require(v.sha(path)==study['receipts'][slot['trial']],'Changed record')
        data=v.read(path)
        src=sources[slot['condition']]
        key=src['file']
        require(data['slot']==slot and src['task']==slot['task']
                and data['task']['deliverable']==key and set(data['initial'])=={'spec.md',key}
                and fingerprint(data['initial']['spec.md'])==src['spec']
                and fingerprint(data['initial'][key])==src['initial'], 'Unexpected material')
        for q in data['requests']:
            key=q['response']['id']
            require(key and key not in ids,'Duplicate response')
            ids.add(key)
        rows.append(replay(data))
    require(len(rows)==len(study['receipts'])==len({z['trial'] for z in rows}),'Duplicated trial')
    require(sum(r['tokens'] for r in rows)==study['usage']['tokens'],'Usage drift')
    paired(rows)
    return rows


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('study',type=Path)
    args=p.parse_args()
    rows=review(args.study)
    print(json.dumps(dict(rows=rows,effects=paired(rows)),indent=2))
