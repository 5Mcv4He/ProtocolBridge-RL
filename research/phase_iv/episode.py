"""Frozen four-tool loop with a separable public observation adapter.

Raw validation reproduces diagnostics and all three grades. Portable
playback reissues no model calls and executes no untrusted HDL.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from research.phase_iii.exchange import receipt, evidence_files, behavior
from research.phase_iii import reader
from . import diagnosis
from .audio_suite import v, require, fingerprint


def run(folder,meta,files,grade,slot,send,*,prefix=None):
    require(v.sha(files['spec.md'])==slot['spec'],'Specification drift')
    s = v.start(folder,meta,files,grade,v.Limits(**slot['limits']))
    diagnosis.attach(s,slot,prefix=prefix)
    ticks = []

    def clock():
        ticks.append(time.monotonic())
        return ticks[-1]

    stop = v.solve(s,send,clock)
    v.save(folder/'stop.json',dict(clock=ticks,reason=stop,actions=s.actions,
                                    tests=s.tests,submitted=s.submitted))
    result = s.finalize(True)
    v.save(folder/'terminal.json',result)
    if s.submitted:
        f = s.out/'submission'/s.filename
        extra = grade(f,folder/'reserved','heldout')
        require(v.sha(f)==result['source_sha256']==extra['source_sha256'],'Changed delivery')
        v.save(folder/'reserved.json',extra)


def replay(data):
    """Check request digests and state against recorded visible messages."""
    slot,meta,a = data['slot'],data['task'],data['audit']
    reader.check(data,set())
    name = meta['deliverable']
    require(set(data['initial'])=={'spec.md',name} and name in ('policy.sv','target.sv')
            and data['provider']=='deepseek' and data['model']=='deepseek-flash','Unknown profile')
    events = []
    calls = []
    fired = set()
    tokens = cache = 0

    def send(i,body,timeout):
        nonlocal tokens,cache
        req = data['calls'][i-1]
        require(req['request']==v.api.digest(body),'Different delivered context')
        msg = req['response']
        tokens += v.api.metering(msg)[2]
        cache += msg['usage']['prompt_cache_hit_tokens']
        calls.extend((i,tokens,c['function']['name']) for c in v.api.calls(msg)[0])
        return msg

    def grade(f,d,role):
        r = data['public'][d.name]
        require(role=='public' and d.name not in fired and v.sha(f)==r['source_sha256'],'Wrong revision')
        fired.add(d.name)
        return r

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {k:root/k for k in data['initial']}
        for k,f in files.items():
            f.write_bytes(data['initial'][k].encode())
        s = v.start(root,meta,files,grade,v.Limits(**slot['limits']))
        diagnosis.attach(s,slot,recorded=data['trace'])
        stop = data['stop']
        clock = iter(stop['clock'])
        reason = v.solve(s,send,lambda:next(clock))
        require(reason==stop['reason']==a['stop'] and sorted(stop['clock'])==stop['clock']
                and next(clock,None) is None and s.trace==data['trace']
                and s.actions==stop['actions']==a['actions'] and s.request==a['requests']
                and s.tests==a['tests']==stop['tests'] and s.submitted==a['submitted']==stop['submitted']
                and fired==set(data['public']) and tokens==a['tokens'],'Timeline drift')
        times = dict.fromkeys(fired,'public')
        if s.submitted:
            times.update(terminal='terminal',reserved='heldout')
            require(v.sha(s.out/'submission'/name)==a['source'],'Submission drift')
        require({k:x['role'] for k,x in data['times'].items()}==times,'Unbound resource charge')
    current,left = slot['initial'],slot['limits']['tests']
    for action,(step,spent,tool) in zip(s.trace,calls):
        z = dict(action=action['action_index'],request=step,tokens=spent,tool=tool,
                 delivered=action['observation_delivered'])
        if not action['executed']:
            z['reason'] = action['observation']['reason']
        elif tool=='edit':
            current = fingerprint(action['action']['content'])
        elif tool=='test':
            z['status'] = action['observation']['status']
            left -= 1
        events.append(dict(z,version=current,left=left))
    require(len(events)==s.actions,'Missing action')
    facts = behavior(events,slot['initial'],a['submitted'],a['reward'])
    return dict({**slot,**a,**facts},cache_tokens=cache,seconds=data['seconds'],
                grade_seconds=sum(t['seconds'] for t in data['times'].values()))


def inspect(folder,meta,files,g,review,slot):
    session = folder/'session'
    stop = v.read(folder/'stop.json')
    trace = v.read(session/'trace.json')
    name = meta['deliverable']
    initial = files[name].read_bytes().decode()
    text = initial
    public = {}
    edits = set()
    for e in trace:
        if not e['executed']:
            continue
        i = e['action_index']
        action = e['action']
        if action['tool']=='edit':
            text = action['content']
            path = session/f'candidate-{i:02d}.sv'
            require(text.encode()==path.read_bytes(),'Changed revision')
            edits.add(path)
        if action['tool']=='test':
            key = f'public-{i:02d}'
            r = review(g,session/key,'public',fingerprint(text))
            public[key] = receipt(r)
            obs = e['observation']
            if r['category']=='transition_mismatch' and slot['arm']!='A':
                require(diagnosis.report(slot,initial,text,g.prefix)==obs['public_sample']
                        and obs['public_sample']['index']==r['observation']['index'],'Failed reproduction')
            else:
                require('public_sample' not in obs,'Unexpected diagnostic')
    require(set(session.glob('candidate-*'))==edits and
            {p.name for p in session.glob('public-*')}==set(public),'Unlinked evidence')
    result = v.read(folder/'terminal.json')
    extra = {}
    if stop['submitted']:
        h = fingerprint(text)
        require(v.sha(session/'submission'/name)==h and
                review(g,session/'terminal','terminal',h)==result and
                review(g,folder/'reserved','heldout',h)==v.read(folder/'reserved.json'),
                'Regrade mismatch')
        extra['submission'] = text
    else:
        require(not any((folder/p).exists() for p in ('session/terminal','session/submission',
                                                      'reserved','reserved.json')),'Unexpected grade')
    calls = []
    for i,path in enumerate(sorted(folder.glob('api-*.json')),1):
        require(path.name==f'api-{i:02d}.json','Skipped model request')
        z = v.read(path)
        msg = z['response']
        require(not any(c['message'].get('reasoning_content') for c in msg['choices']),'Private content')
        fields = {k:msg[k] for k in ('choices','usage','model','created','system_fingerprint') if k in msg}
        calls.append(dict(request=v.api.digest(z['request']),seconds=z['ended']-z['started'],
                          response=dict(fields,id=v.api.digest(msg['id']))))
    counts = dict(starts=1,requests=len(calls),actions=stop['actions'],tests=stop['tests'],
                  submitted=stop['submitted'],source=result.get('source_sha256'),stop=stop['reason'],
                  reward=result['reward'],category=result['category'],
                  tokens=sum(v.api.metering(q['response'])[2] for q in calls),
                  server_models=sorted({q['response']['model'] for q in calls}))
    sealed = folder/'completion.json'
    data = dict(schema='public-observation-1',provider='deepseek',model='deepseek-flash',
                token_ids=None,behavior_probabilities=None,exact_weights=None,
                seal=v.sha(sealed) if sealed.exists() else v.sha(folder/'plan.json'),slot=slot,
                task=meta,initial={k:f.read_bytes().decode() for k,f in files.items()},
                calls=calls,trace=trace,stop=stop,public=public,terminal=receipt(result),
                audit=counts,seconds=v.read(folder/'elapsed.json')['seconds'],
                times={p.stem[5:]:v.read(p) for p in folder.glob('time-*.json')},**extra)
    replay(data)
    return data


def validate(*args):
    return inspect(*args)['audit']


def project(folder,meta,files,g,review):
    require(v.read(folder/'completion.json')['files']==evidence_files(folder),'Unsealed trial')
    data = inspect(folder,meta,files,g,review,v.read(folder/'plan.json')['slot'])
    require(data['audit']==v.read(folder/'result.json'),'Different audit')
    return data
