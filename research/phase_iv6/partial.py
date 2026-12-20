"""Account for an incomplete tool message after observed actions. No retry or submit."""
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iii.exchange import v, require, fingerprint
from research.phase_iv import bench


TIMEOUT = 'e84537445e0104e1176167e9d52e82e094b7aa579c411b2de17d9866a41cdd4d'


def replay(doc,seen):
    slot,meta,calls = doc['slot'],doc['task'],doc['calls']
    stalled = doc['schema']=='timeout-scope-1'
    require((stalled or doc['schema']=='truncated-scope-1') and doc['model']=='deepseek-flash'
            and doc['provider']=='deepseek' and 'instrument' in slot
            and not {'reserved','submission','heldout','reference'} & doc.keys()
            and doc['terminal']==dict(reward=None,category='agent_incomplete')
            and meta['task_id']==slot['task'] and set(doc['initial'])=={meta['deliverable'],'spec.md'}
            and fingerprint(doc['initial']['spec.md'])==slot['spec']
            and fingerprint(doc['initial'][meta['deliverable']])==slot['initial'],'Changed partial run')
    costs = []
    tests = set()
    failures = []

    def send(i,body,timeout):
        item = calls[i-1]
        m = item['response']
        require(i==len(costs)+1 and item['request']==v.api.digest(body)
                and m['id'] not in seen and m['model']==doc['model'] and
                not any(c['message'].get('reasoning_content') for c in m['choices']), 'Receipt mismatch')
        seen.add(m['id'])
        costs.append(v.api.metering(m))
        return m

    def public(src,out,role):
        if stalled and out.name=='public-12':
            # The session translates grader exceptions into ENV_ERROR. Validate
            # the identity outside this callback so a bad binding cannot pass.
            failures.append((role,v.sha(src),len(tests),slot['trial']))
            raise ValueError('Inconclusive simulation')
        r = doc['public'][out.name]
        require(role=='public' and out.name not in tests and r['source_sha256']==v.sha(src),
                'Public grade mismatch')
        tests.add(out.name)
        return r

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {name:root/name for name in doc['initial']}
        for k,f in files.items():
            f.write_bytes(doc['initial'][k].encode())
        s = v.start(root,meta,files,public,v.Limits(**slot['limits']))
        try:
            clock = iter(doc['stop']['clock']) if stalled else None
            result = bench.solve(s,slot,send,lambda:next(clock) if stalled else 0,
                                 bench.port.delivered(slot,doc['trace']))
        except ValueError as error:
            require(not stalled and str(error)=='Unfinished function list','Unexpected exception')
        else:
            require(failures==[('public',TIMEOUT,3,'iv6-2-burst-scope-047-C')],
                    'Unrecognized time limit')
            require(stalled and result==doc['stop']['reason']=='public_infrastructure'
                    and next(clock,None) is None and doc['stop']['actions']==12 and s.tests==4
                    and doc['stop']['tests']==4 and not doc['stop']['submitted']
                    and s.trace[-1]['observation']['status']=='ENV_ERROR','Missing stop')
        require(len(calls)==len(costs)==s.request and not s.submitted and s.trace==doc['trace']
                and s.tests==len(tests)+int(stalled) and set(doc['times'])==set(doc['public'])==tests
                and all(x['role']=='public' and x['seconds']>0 for x in doc['times'].values())
                and (stalled or calls[-1]['response']['choices'][0]['finish_reason']=='length'
                and costs[-1][1]==slot['limits']['output']),'Wrong truncation boundary')
    expected = dict(starts=1,requests=len(calls),tokens=sum(t[2] for t in costs),
                    actions=len(doc['trace']),tests=s.tests,submitted=False,source=None,
                    stop='public_infrastructure' if stalled else 'truncated_call',
                    category='simulation_inconclusive' if stalled else 'agent_incomplete',reward=None,
                    server_models=[doc['model']])
    require(doc['audit']==expected,'Accounting drift')
    return expected


def diagnose(doc,prefix):
    """Recheck the ungraded public revision separately. Never submit the edited variant."""
    from task_families.burst_audit import design, score
    from .restart import simulate, strip_comments

    replay(doc,set())
    slot = doc['slot']
    target, = [p for p in design.targets() if p.name==slot['task']]
    src = doc['trace'][-2]['action']['content']
    require(fingerprint(src)==TIMEOUT,'Different revision')
    first = src.index('     if(wi==0) begin mem')
    last = src.index('     if(dest==ra)',first)
    writes = src[first:last].replace(']=patch',']<=patch').replace(']=bits',']<=bits')
    step = "if(put) begin wi<=wi+1'b1;"
    edited = (src[:first]+src[last:]).replace(step,"if(put) begin\n"+writes+"wi<=wi+1'b1;")
    require(edited.count(']<=patch')==8,'Changed write sites')
    initial = doc['initial'][doc['task']['deliverable']]
    for name,program,role in (('initial',initial,'public'),('observed',src,'public'),
                              ('clocked_public',edited,'public'),('clocked_terminal',edited,'terminal')):
        obs = simulate(prefix,score.material(target,role),strip_comments(program))
        yield name,{k:x for k,x in obs.items() if not k.endswith('_s')}
