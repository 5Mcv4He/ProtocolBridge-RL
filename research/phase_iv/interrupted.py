"""After-dispatch public interruptions retain the start and no binary grade."""
from verification_components.rtl_interface_v1.ports import strip_comments
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iii import reader
from research.phase_iii.exchange import v,require,fingerprint,receipt,evidence_files
from research.phase_ii import challenge


def check(doc,seen):
    if doc["schema"]=="reservation-stop-1":
        from . import curtail
        return curtail.replay(doc,seen)[1]
    if doc["schema"]=="truncated-call-1":
        from . import truncated
        return truncated.replay(doc,seen)[1]
    if doc['schema']!='public-stop-1':
        return reader.check(doc,seen)
    return replay(doc,seen)[1]


def replay(doc,seen):
    failure = doc['interruption']
    a = doc['audit']
    end = doc['stop']
    slot = doc['slot']
    meta = doc['task']
    visible = doc['initial']
    last = doc['trace'][-1]
    require(doc['schema']=='public-stop-1' and slot['feedback']=='category'
            and doc['provider']=='deepseek' and doc['model']=='deepseek-flash'
            and doc['token_ids'] is doc['behavior_probabilities'] is doc['exact_weights'] is None
            and not {'submission','reserved','heldout','reference'} & doc.keys()
            and doc['terminal']==dict(reward=None,category='agent_incomplete')
            and a['category']=='agent_incomplete' and a['reward'] is a['source'] is None
            and not a['submitted'] and not end['submitted'] and a['starts']==1
            and failure==dict(stage='public_simulation',reason='timeout_reproduced',
                              type='ValueError',action=end['actions'])
            and meta==dict(task_id=slot['task'],deliverable='target.sv')
            and set(visible)=={'target.sv','spec.md'}
            and fingerprint(visible['target.sv'])==slot['initial']
            and fingerprint(visible['spec.md'])==slot['spec']
            and last['executed'] and not last['observation_delivered']
            and last['observation']['status']=='ENV_ERROR'
            and end['clock']==sorted(end['clock']) and len(doc['seal'])==64,'Ineligible stop')
    bills = []
    graded = set()
    errors = []

    def send(i,body,timeout):
        event = doc['calls'][i-1]
        msg = event['response']
        require(msg['id'] not in seen and msg['model']==doc['model']
                and event['request']==v.api.digest(body),'Unexpected API record')
        seen.add(msg['id'])
        p,b,t = v.api.metering(msg)
        hit = msg['usage']['prompt_cache_hit_tokens']
        require(type(hit) is int and 0<=hit<=p,'Usage')
        bills.append((b,t,hit))
        return msg

    def grade(path,d,role):
        require(role=='public','Unexpected dispatch')
        if d.name==f"public-{end['actions']:02d}":
            errors.append(v.sha(path))
            raise ValueError('Interrupted public grade')
        r = doc['public'][d.name]
        require(r['source_sha256']==v.sha(path) and d.name not in graded
                and r['evaluation_role']=='public','Wrong receipt')
        graded.add(d.name)
        return r

    limits = v.Limits(**slot['limits'])
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {k:root/k for k in visible}
        for k,f in files.items():
            f.write_bytes(visible[k].encode())
        session = v.start(root,meta,files,grade,limits)
        ticks = iter(end['clock'])
        reason = v.solve(session,send,lambda:next(ticks))
        require(reason==a['stop']==end['reason']=='public_infrastructure'
                and errors==[last['observation']['source_sha256']] and session.trace==doc['trace']
                and next(ticks,None) is None and graded==set(doc['public'])==set(doc['times'])
                and session.actions==a['actions']==end['actions']
                and session.tests==a['tests']==end['tests']==len(graded)+1
                and session.request==len(bills)==a['requests']==len(doc['calls']),'Timeline drift')
    output,total,hit = map(sum,zip(*bills))
    require(total==a['tokens'],'Token drift')
    tests = [e['observation']['status'] for e in doc['trace'] if e['executed']
             and e['action']['tool']=='test' and e['observation']['status']!='ENV_ERROR']
    facts = dict(seconds=doc['seconds'],grade_seconds=sum(o['seconds'] for o in doc['times'].values()),
                 first=tests[0] if tests else 'NONE',after_cap_changes=0,exhausted=a['tests']==limits.tests,
                 regression_observed=reader.signals(doc)['pass_then_fail'],repair_opportunity_chain=False)
    return dict({**slot,**a,**facts}),dict(repair=False,tokens=total,output=output,cache=hit,
                                        submitted=False,untested=False,interrupted=True)


def project(folder,meta,files,g,review):
    """Operator review requires actual reproduction on the interrupted source."""
    session = folder/'session'
    plan = v.read(folder/'plan.json')
    stop = v.read(folder/'stop.json')
    i = stop['actions']
    path = session/f'public-{i:02d}'
    f = path/'target.sv'
    trace = v.read(session/'trace.json')
    require(not (path/'result.json').exists() and v.sha(f)==trace[-1]['observation']['source_sha256']
            and v.read(session/f'internal-error-{i:02d}.json')==dict(exception_type='ValueError')
            and not any((folder/name).exists() for name in ('reserved','session/submission','session/terminal'))
            and not g.policy(f.read_text()),'Unexpected failure')
    retry = challenge.simulate(g.prefix,g.steps.material(g.c,'public'),strip_comments(f.read_text()))
    require(retry['status']=='simulation_timeout','Timeout not reproduced')
    public = {}
    for e in trace:
        j = e['action_index']
        if e['executed'] and e['action']['tool']=='edit':
            require((session/f'candidate-{j:02d}.sv').read_bytes()==e['action']['content'].encode(),
                    'Edit drift')
        if e['executed'] and e['action']['tool']=='test' and j!=i:
            key = f'public-{j:02d}'
            public[key] = receipt(review(g,session/key,'public',e['observation']['source_sha256']))
    calls = []
    for f in sorted(folder.glob('api-*.json')):
        item = v.read(f)
        msg = item['response']
        require(not any(c['message'].get('reasoning_content') for c in msg['choices']),'Unexpected content')
        fields = {k:msg[k] for k in ('choices','usage','model','created','system_fingerprint') if k in msg}
        calls.append(dict(request=v.api.digest(item['request']),seconds=item['ended']-item['started'],
                          response=dict(fields,id=v.api.digest(msg['id']))))
    counts = dict(requests=len(calls),tokens=sum(v.api.metering(q['response'])[2] for q in calls),
                  actions=i,tests=stop['tests'],submitted=False,source=None,stop=stop['reason'],
                  starts=1,category='agent_incomplete',reward=None,server_models=['deepseek-flash'])
    data = dict(schema='public-stop-1',provider='deepseek',model='deepseek-flash',slot=plan['slot'],
                seal=v.api.digest(evidence_files(folder)),task=meta,calls=calls,
                token_ids=None,behavior_probabilities=None,exact_weights=None,
                initial={k:f.read_bytes().decode() for k,f in files.items()},audit=counts,
                trace=trace,terminal=receipt(v.read(folder/'terminal.json')),stop=stop,public=public,
                times={f.stem[5:]:v.read(f) for f in folder.glob('time-*.json')},
                seconds=v.read(folder/'elapsed.json')['seconds'],
                interruption=dict(stage='public_simulation',reason='timeout_reproduced',action=i,type='ValueError'))
    check(data,set())
    return data
