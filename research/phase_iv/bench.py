"""Live public measurements and byte-for-byte tool replay for two artifact types."""
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from research.phase_iii.exchange import v, require, receipt, evidence_files, behavior, fingerprint
from research.phase_iii import reader
from . import instruments as port


def solve(s,slot,send,clock,recorded=None):
    port.attach(s,slot,recorded)
    return v.solve(s,lambda i,b,t:send(i,port.request(slot,b),t),clock)


def run(folder,meta,files,grade,slot,send):
    s = v.start(folder,meta,files,grade,v.Limits(**slot['limits']))
    ticks = []

    def clock():
        ticks.append(time.monotonic())
        return ticks[-1]

    end = solve(s,slot,send,clock)
    v.save(folder/'stop.json',dict(clock=ticks,reason=end,actions=s.actions,tests=s.tests,submitted=s.submitted))
    result = s.finalize(True)
    v.save(folder/'terminal.json',result)
    if s.submitted:
        src = s.out/'submission'/s.filename
        reserved = grade(src,folder/'reserved','heldout')
        require(v.sha(src)==result['source_sha256']==reserved['source_sha256'],'Revision drift')
        v.save(folder/'reserved.json',reserved)


def replay(doc):
    row = reader.check(doc,set())
    slot,meta,a = doc['slot'],doc['task'],doc['audit']
    require(doc['model']=='deepseek-flash' and doc['provider']=='deepseek','Provider')
    instruments = port.delivered(slot,doc['trace'])
    stop = doc['stop']
    clock = iter(stop['clock'])
    requests = []
    actions = []
    tests = set()

    def send(i,body,timeout):
        call = doc['calls'][i-1]
        require(v.api.digest(body)==call['request'],'Visible input changed')
        message = call['response']
        requests.append(message['usage']['total_tokens'])
        actions.extend((i,sum(requests)) for _ in v.api.calls(message)[0])
        return message

    def grade(src,out,role):
        r = doc['public'][out.name]
        require(role=='public' and out.name not in tests and r['source_sha256']==v.sha(src),'Wrong check')
        tests.add(out.name)
        return r

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        paths = {name:root/name for name in doc['initial']}
        for k,p in paths.items():
            p.write_bytes(doc['initial'][k].encode())
        s = v.start(root,meta,paths,grade,v.Limits(**slot['limits']))
        result = solve(s,slot,send,lambda:next(clock),instruments)
        require(s.trace==doc['trace'] and result==stop['reason']==a['stop']
                and s.actions==a['actions']==stop['actions'] and s.tests==a['tests']==stop['tests']
                and s.submitted==a['submitted']==stop['submitted'] and len(requests)==a['requests']
                and sorted(stop['clock'])==stop['clock'] and next(clock,None) is None,'Replay drift')
    roles = dict.fromkeys(tests,'public')
    if a['submitted']:
        roles.update(terminal='terminal',reserved='heldout')
    require({k:x['role'] for k,x in doc['times'].items()}==roles,'Incomplete timing')
    current = slot['initial']
    left = slot['limits']['tests']
    events = []
    for e,(step,tokens) in zip(doc['trace'],actions):
        action = e['action']
        evt = dict(request=step,tokens=tokens,tool=action.get('tool'),action=e['action_index'],
                   delivered=e['observation_delivered'])
        if not e['executed']:
            evt.update(reason=e['observation']['reason'])
        elif evt['tool']=='edit':
            current = fingerprint(action['content'])
        elif evt['tool']=='test':
            left -= 1
            evt.update(status=e['observation']['status'])
        events.append(dict(evt,version=current,left=left))
    facts = behavior(events,slot['initial'],a['submitted'],a['reward'])
    require(len(events)==a['actions'] and row['repair']==facts['repair_opportunity_chain'],'Event drift')
    return dict({**slot,**a,**facts},seconds=doc['seconds'],
                grade_seconds=sum(x['seconds'] for x in doc['times'].values()))


def inspect(folder,meta,files,g,review,slot):
    """Replay every grade. Recompute public signals independently of delivery."""
    session = folder/'session'
    name = meta['deliverable']
    trace = v.read(session/'trace.json')
    scopes = port.delivered(slot,trace)
    current = files[name].read_bytes().decode()
    public = {}
    edits = set()
    for e in trace:
        if not e['executed']:
            continue
        i,act = e['action_index'],e['action']
        if act['tool']=='edit':
            current = act['content']
            file = session/(f'candidate-{i:02d}'+Path(name).suffix)
            require(file.read_bytes()==current.encode(),'Edit changed')
            edits.add(file)
        if act['tool']=='test':
            key = f'public-{i:02d}'
            record = review(g,session/key,'public',fingerprint(current))
            public[key] = receipt(record)
            if i in scopes:
                require(record['reward']==0 and record['evaluation_role']=='public'
                        and scopes[i]==port.measure(slot,current,i,record['observation']),'Scope drift')
    require(edits==set(session.glob('candidate-*')) and set(public)=={p.name for p in session.glob('public-*')}
            and all(f'public-{i:02d}' in public for i in scopes),'Extra artifact')
    stop = v.read(folder/'stop.json')
    result = v.read(folder/'terminal.json')
    extra = {}
    if stop['submitted']:
        h = fingerprint(current)
        require(v.sha(session/'submission'/name)==h and review(g,session/'terminal','terminal',h)==result
                and review(g,folder/'reserved','heldout',h)==v.read(folder/'reserved.json'),'Regrade changed')
        extra = dict(submission=current)
    else:
        require(not any((folder/p).exists() for p in ('session/terminal','session/submission',
                                                     'reserved','reserved.json')),'Unexpected result')
    calls = []
    for i,path in enumerate(sorted(folder.glob('api-*.json')),1):
        r = v.read(path)
        msg = r['response']
        require(path.name==f'api-{i:02d}.json' and
                not any(c['message'].get('reasoning_content') for c in msg['choices']),'Call drift')
        fields = {k:msg[k] for k in ('choices','usage','model','created','system_fingerprint') if k in msg}
        calls.append(dict(request=v.api.digest(r['request']),seconds=r['ended']-r['started'],
                          response=dict(fields,id=v.api.digest(msg['id']))))
    audit = dict(starts=1,actions=stop['actions'],tests=stop['tests'],stop=stop['reason'],
                 source=result.get('source_sha256'),reward=result['reward'],category=result['category'],
                 tokens=sum(v.api.metering(q['response'])[2] for q in calls),requests=len(calls),
                 submitted=stop['submitted'],server_models=['deepseek-flash'])
    seal = folder/'completion.json'
    doc = dict(schema='public-observation-1',provider='deepseek',model='deepseek-flash',
               token_ids=None,behavior_probabilities=None,exact_weights=None,slot=slot,
               seal=v.sha(seal if seal.exists() else folder/'plan.json'),task=meta,
               initial={k:f.read_bytes().decode() for k,f in files.items()},audit=audit,
               trace=trace,public=public,terminal=receipt(result),stop=stop,calls=calls,
               seconds=v.read(folder/'elapsed.json')['seconds'],
               times={p.stem[5:]:v.read(p) for p in folder.glob('time-*.json')},**extra)
    replay(doc)
    return doc


def validate(*args):
    return inspect(*args)['audit']


def project(folder,meta,files,g,review):
    require(v.read(folder/'completion.json')['files']==evidence_files(folder),'Unsealed candidate')
    doc = inspect(folder,meta,files,g,review,v.read(folder/'plan.json')['slot'])
    require(doc['audit']==v.read(folder/'result.json'),'Audit drift')
    return doc
