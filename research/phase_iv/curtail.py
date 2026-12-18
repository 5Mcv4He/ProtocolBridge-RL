"""Reconcile a paid repair prefix ending before the next request could be booked.

Replay ends at a proposed request. The local controller's dispatch mark on
the preceding observation is not evidence of delivery to the service.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from research.phase_iii import reader
from research.phase_iii.exchange import v,require,fingerprint,receipt,evidence_files
from . import diagnosis


class NotSent(Exception):
    pass


def replay(d,seen):
    slot,meta,a = d['slot'],d['task'],d['audit']
    ending = d['interruption']
    require(d['schema']=='reservation-stop-1' and d['provider']=='deepseek'
            and d['model']=='deepseek-flash' and d['terminal']==dict(reward=None,category='agent_incomplete')
            and d['token_ids'] is d['behavior_probabilities'] is d['exact_weights'] is None
            and not {'submission','reserved','heldout','reference'} & d.keys()
            and meta==dict(task_id=slot['task'],deliverable='target.sv')
            and set(d['initial'])=={'target.sv','spec.md'}
            and fingerprint(d['initial']['spec.md'])==slot['spec']
            and fingerprint(d['initial']['target.sv'])==slot['initial'],'Unexpected interruption')
    bills = []
    public = set()
    received = []

    def send(i,body,timeout):
        if i==len(d['calls'])+1:
            upper = len(json.dumps(body,ensure_ascii=False).encode())+2048+body['max_tokens']
            require(ending==dict(stage='reservation',request=v.api.digest(body),upper=upper),
                    'Unbound proposed request')
            raise NotSent
        c = d['calls'][i-1]
        msg = c['response']
        require(v.api.digest(body)==c['request'] and msg['id'] not in seen and msg['model']==d['model']
                and not any(x['message'].get('reasoning_content') for x in msg['choices']),'Call drift')
        _,out,total = v.api.metering(msg)
        seen.add(msg['id'])
        bills.append((out,total,msg['usage']['prompt_cache_hit_tokens']))
        received.extend([i<len(d['calls'])]*len(v.api.calls(msg)[0]))
        return msg

    def grade(src,dest,role):
        r = d['public'][dest.name]
        require(role==r['evaluation_role']=='public' and dest.name not in public and
                r['source_sha256']==v.sha(src),'Wrong candidate or role')
        public.add(dest.name)
        return r

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {k:root/k for k in d['initial']}
        for k,f in files.items():
            f.write_bytes(d['initial'][k].encode())
        s = v.start(root,meta,files,grade,v.Limits(**slot['limits']))
        diagnosis.attach(s,slot,recorded=d['trace'])
        try:
            v.solve(s,send,lambda:0)
        except NotSent:
            pass
        else:
            raise ValueError('Unreproduced interruption')
        for e,delivered in zip(s.trace,received,strict=True):
            e['observation_delivered'] = delivered
        require(s.trace==d['trace'] and not s.submitted and len(bills)==len(d['calls'])>0 and
                public==set(d['public'])==set(d['times']) and len(public)==s.tests and
                all(t['role']=='public' for t in d['times'].values()),'Timeline drift')
    output,tokens,cache = map(sum,zip(*bills))
    require(a==dict(starts=1,requests=len(bills),tokens=tokens,actions=s.actions,tests=s.tests,
                    submitted=False,source=None,stop='reservation',category='agent_incomplete',
                    reward=None,server_models=[d['model']]),'Counts drift')
    results = [e['observation']['status'] for e in d['trace']
               if e['executed'] and e['action']['tool']=='test']
    fields = dict(first=results[0] if results else 'NONE',seconds=d['seconds'],
                  grade_seconds=sum(t['seconds'] for t in d['times'].values()),
                  after_cap_changes=None,exhausted=s.tests==slot['limits']['tests'],
                  regression_observed=reader.signals(d)['pass_then_fail'],repair_opportunity_chain=False)
    return dict({**slot,**a,**fields}),dict(repair=False,tokens=tokens,output=output,cache=cache,
                                           submitted=False,untested=False,interrupted=True)


def project(folder,meta,files,g,review):
    """Bind actual receipts, grade directories and actions to an unissued continuation."""
    plan = v.read(folder/'plan.json')
    slot = plan['slot']
    session = folder/'session'
    trace = v.read(session/'trace.json')
    require(not any((folder/name).exists() for name in (
        'stop.json','terminal.json','reserved','session/terminal','session/submission','completion.json')),
        'Unexpected end')
    public = {}
    initial = current = files['target.sv'].read_bytes().decode()
    edits = set()
    for e in trace:
        if not e['executed']:
            continue
        i,act = e['action_index'],e['action']
        if act['tool']=='edit':
            current = act['content']
            path = session/f'candidate-{i:02d}.sv'
            require(path.read_bytes()==current.encode(),'Different edit')
            edits.add(path)
        if act['tool']=='test':
            key = f'public-{i:02d}'
            r = review(g,session/key,'public',fingerprint(current))
            public[key] = receipt(r)
            if r['category']=='transition_mismatch' and slot['arm']!='A':
                require(e['observation']['public_sample']==diagnosis.report(slot,initial,current,g.prefix),
                        'Changed reading')
    require(edits==set(session.glob('candidate-*')) and
            set(public)=={p.name for p in session.glob('public-*')},'Unbound evidence')
    calls = []
    responses = []
    for i,path in enumerate(sorted(folder.glob('api-*.json')),1):
        item = v.read(path)
        msg = item['response']
        require(path.name==f'api-{i:02d}.json','Missing dispatch')
        fields = {k:msg[k] for k in ('choices','usage','model','created','system_fingerprint') if k in msg}
        calls.append(dict(request=v.api.digest(item['request']),seconds=item['ended']-item['started'],
                          response=dict(fields,id=v.api.digest(msg['id']))))
        responses.extend([i]*len(v.api.calls(msg)[0]))
    for e,i in zip(trace,responses,strict=True):
        e['observation_delivered'] = i<len(calls)
    ending = {}

    def stop(i,body,timeout):
        if i<=len(calls):
            return calls[i-1]['response']
        ending.update(stage='reservation',request=v.api.digest(body),
                      upper=len(json.dumps(body,ensure_ascii=False).encode())+2048+body['max_tokens'])
        raise NotSent
    with TemporaryDirectory() as tmp:
        s = v.start(Path(tmp),meta,files,lambda src,out,role:public[out.name],v.Limits(**slot['limits']))
        diagnosis.attach(s,slot,recorded=trace)
        try:
            v.solve(s,stop,lambda:0)
        except NotSent:
            pass
    counts = dict(starts=1,requests=len(calls),actions=len(trace),tests=len(public),submitted=False,
                  source=None,stop='reservation',reward=None,category='agent_incomplete',
                  tokens=sum(v.api.metering(q['response'])[2] for q in calls),server_models=['deepseek-flash'])
    doc = dict(schema='reservation-stop-1',provider='deepseek',model='deepseek-flash',slot=slot,
               seal=v.api.digest(evidence_files(folder)),task=meta,calls=calls,
               token_ids=None,behavior_probabilities=None,exact_weights=None,
               initial={k:f.read_bytes().decode() for k,f in files.items()},audit=counts,
               trace=trace,terminal=dict(reward=None,category='agent_incomplete'),public=public,
               times={f.stem[5:]:v.read(f) for f in folder.glob('time-*.json')},
               seconds=item['ended']-plan['started'],interruption=ending)
    replay(doc,set())
    return doc
