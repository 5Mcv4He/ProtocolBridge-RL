"""Audit a partial tool message. No arguments from the truncated call are executed."""
from pathlib import Path
from tempfile import TemporaryDirectory
from research.phase_iii.exchange import v, require, fingerprint, evidence_files


def replay(d,seen):
    s,meta,a = d['slot'],d['task'],d['audit']
    require(d['schema']=='truncated-before-test-2' and s['feedback']=='category'
            and d['provider']=='deepseek' and d['model']=='deepseek-flash'
            and d['terminal']==dict(reward=None,category='agent_incomplete')
            and not d['times'] and not d['public'] and 'submission' not in d
            and meta==dict(task_id=s['task'],deliverable='target.sv')
            and set(d['initial'])=={'target.sv','spec.md'}
            and fingerprint(d['initial']['spec.md'])==s['spec']
            and fingerprint(d['initial']['target.sv'])==s['initial'],'Unexpected stop')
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

    def deny(*args):
        raise AssertionError('Unexpected grade')

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {k:root/k for k in d['initial']}
        for k,f in files.items():
            f.write_bytes(d['initial'][k].encode())
        session = v.start(root,meta,files,deny,v.Limits(**s['limits']))
        try:
            v.solve(session,send,lambda:0)
        except ValueError as error:
            require(str(error)=='Unfinished function list','Other interruption')
        else:
            raise ValueError('No truncation')
        require(not session.submitted and d['trace']==session.trace
                and all(e['action']['tool'] in ('read','edit') for e in d['trace'])
                and len(usage)==len(d['calls'])==session.request
                and d['calls'][-1]['response']['choices'][0]['finish_reason']=='length'
                and usage[-1][0]==s['limits']['output'],'Unexpected call')
    output,tokens,cache = map(sum,zip(*usage))
    require(a==dict(requests=len(usage),tokens=tokens,actions=len(d['trace']),tests=0,
                    submitted=False,source=None,stop='truncated_call',starts=1,
                    category='agent_incomplete',reward=None,server_models=[d['model']]),'Counts')
    return dict(**s,**a,seconds=d['seconds'],grade_seconds=0,first='NONE',after_cap_changes=0,
                exhausted=False,regression_observed=False,repair_opportunity_chain=False),dict(
                    repair=False,tokens=tokens,output=output,cache=cache,submitted=False,
                    untested=False,interrupted=True)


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
            candidate = folder/'session'/('candidate-%02d.sv' % event['action_index'])
            require(v.sha(candidate) == fingerprint(event['action']['content']), 'Lost candidate')
    counts = dict(requests=len(calls),tokens=sum(v.api.metering(q['response'])[2] for q in calls),
                  actions=len(trace),tests=0,submitted=False,source=None,stop='truncated_call',
                  starts=1,category='agent_incomplete',reward=None,server_models=['deepseek-flash'])
    d = dict(schema='truncated-before-test-2',provider='deepseek',model='deepseek-flash',slot=plan['slot'],
             seal=v.api.digest(evidence_files(folder)),task=meta,calls=calls,
             token_ids=None,behavior_probabilities=None,exact_weights=None,
             initial={k:f.read_bytes().decode() for k,f in files.items()},audit=counts,
             trace=trace,terminal=dict(reward=None,category='agent_incomplete'),public={},
             times={},seconds=item['ended']-plan['started'])
    replay(d,set())
    return d
