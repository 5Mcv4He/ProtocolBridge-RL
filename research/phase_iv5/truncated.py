"""Audit a partial tool message. No arguments from the truncated call are executed."""
from pathlib import Path
from tempfile import TemporaryDirectory
from research.phase_iii.exchange import v, require, fingerprint, evidence_files


def replay(d,seen):
    s,meta,a = d['slot'],d['task'],d['audit']
    tested = d['schema']=='interrupted-pin-map-1'
    filename = 'patterns.json' if tested else 'target.sv'
    if tested:
        from . import trim,maps
        require(s in trim.panel() and set(d['times'])==set(d['public']) and
                len(d['times'])==1 and all(t['role']=='public' and t['seconds']>0
                                          for t in d['times'].values()),'Unbound test')
    else:
        require(d['schema']=='truncated-before-test-2' and not d['times'] and not d['public'],
                'Unexpected test')
    require(s['feedback']=='category'
            and d['provider']=='deepseek' and d['model']=='deepseek-flash'
            and d['terminal']==dict(reward=None,category='agent_incomplete')
            and 'submission' not in d
            and meta==dict(task_id=s['task'],deliverable=filename)
            and set(d['initial'])=={filename,'spec.md'}
            and fingerprint(d['initial']['spec.md'])==s['spec']
            and fingerprint(d['initial'][filename])==s['initial'],'Unexpected stop')
    usage = []

    def send(i,body,timeout):
        c = d['calls'][i-1]
        m = c['response']
        require(c['request']==v.api.digest(body) and m['id'] not in seen and m['model']==d['model'],
                'Request mismatch')
        seen.add(m['id'])
        _,b,t = v.api.metering(m)
        usage.append((b,t,m['usage']['prompt_cache_hit_tokens']))
        return m

    fired = set()

    def public(src,dest,role):
        require(tested and role=='public' and dest.name not in fired,'Unexpected grade')
        result = d['public'][dest.name]
        require(result==dict(evaluation_role=role,source_sha256=v.sha(src),reward=0,
                             verification_complete=True,category='insufficient_detection')
                and maps.signature(s,src.read_text(),d['initial'][filename]),'Unverified test')
        fired.add(dest.name)
        return result

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {k:root/k for k in d['initial']}
        for k,f in files.items():
            f.write_bytes(d['initial'][k].encode())
        session = v.start(root,meta,files,public,v.Limits(**s['limits']))
        if tested:
            trim.attach(session,s)
        try:
            v.solve(session,send,lambda:0)
        except ValueError as error:
            require(str(error)=='Unfinished function list','Other interruption')
        else:
            raise ValueError('No truncation')
        permitted = ('read','edit','test') if tested else ('read','edit')
        require(not session.submitted and d['trace']==session.trace
                and fired==set(d['public'])
                and all(e['action']['tool'] in permitted for e in d['trace'])
                and len(usage)==len(d['calls'])==session.request
                and d['calls'][-1]['response']['choices'][0]['finish_reason']=='length'
                and usage[-1][0]==s['limits']['output'],'Unexpected call')
    output,tokens,cache = map(sum,zip(*usage))
    require(a==dict(requests=len(usage),tokens=tokens,actions=len(d['trace']),tests=len(fired),
                    submitted=False,source=None,stop='truncated_call',starts=1,
                    category='agent_incomplete',reward=None,server_models=[d['model']]),'Counts')
    return dict(**s,**a,seconds=d['seconds'],grade_seconds=sum(t['seconds'] for t in d['times'].values()),
                first='FAIL' if tested else 'NONE',after_cap_changes=0,
                exhausted=False,regression_observed=False,repair_opportunity_chain=False),dict(
                    repair=False,tokens=tokens,output=output,cache=cache,submitted=False,
                    untested=False,interrupted=True,**(dict(attempted=1) if tested else {}))


def project(folder,meta,files,g,review):
    plan = v.read(folder/'plan.json')
    calls = []
    for f in sorted(folder.glob('api-*.json')):
        item = v.read(f)
        msg = item['response']
        require(not any(c['message'].get('reasoning_content') for c in msg['choices']),'Unexpected content')
        fields = {k:msg[k] for k in ('choices','usage','model','created','system_fingerprint') if k in msg}
        calls.append(dict(request=v.api.digest(item['request']),seconds=item['ended']-item['started'],
                          response=dict(fields,id=v.api.digest(msg['id']))))
    trace = v.read(folder/'session/trace.json')
    for event in trace:
        if event['executed'] and event['action']['tool']=='edit':
            candidate = folder/'session'/('candidate-%02d%s' % (
                event['action_index'],Path(meta['deliverable']).suffix))
            require(v.sha(candidate) == fingerprint(event['action']['content']), 'Lost candidate')
    from research.cross_model_v1.exchange import receipt
    tests = {}
    for path in (folder/'session').glob('public-*'):
        raw = v.read(path/'result.json')
        require(raw==review(g,path,'public',raw['source_sha256']),'Public review failed')
        tests[path.name] = receipt(raw)
    times = {f.stem[5:]:v.read(f) for f in folder.glob('time-*.json')}
    counts = dict(requests=len(calls),tokens=sum(v.api.metering(q['response'])[2] for q in calls),
                  actions=len(trace),tests=len(tests),submitted=False,source=None,stop='truncated_call',
                  starts=1,category='agent_incomplete',reward=None,server_models=['deepseek-flash'])
    d = dict(schema='interrupted-pin-map-1' if tests else 'truncated-before-test-2',provider='deepseek',model='deepseek-flash',slot=plan['slot'],
             seal=v.api.digest(evidence_files(folder)),task=meta,calls=calls,
             token_ids=None,behavior_probabilities=None,exact_weights=None,
             initial={k:f.read_bytes().decode() for k,f in files.items()},audit=counts,
             trace=trace,terminal=dict(reward=None,category='agent_incomplete'),public=tests,
             times=times,seconds=item['ended']-plan['started'])
    replay(d,set())
    return d
