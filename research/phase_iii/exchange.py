"""Public replay. Proves transcript consistency, not fresh simulation or billing."""
from pathlib import Path
from tempfile import TemporaryDirectory

from environment.native_tools.package_batch import evidence_files
from research.cross_model_v1.exchange import receipt
from research.phase_ii import intervention as v
from research.phase_ii.audit import behavior, fingerprint, require
from .observe import attach, CELL, FIFO


def project(folder, meta, files, grader, review):
    """Operator only. Re-evaluate the binding to raw grading records before projection."""
    from .runtime import audit
    slot = v.read(folder/'plan.json')['slot']
    if slot['feedback'] in (CELL, FIFO) or 'kind' in slot:
        counts = validate(folder, meta, files, grader, review, slot)
    else:
        counts = audit(folder, meta, files, grader, review, slot)
    require(v.read(folder/'completion.json')['files'] == evidence_files(folder)
            and counts == v.read(folder/'result.json'), 'Unsealed run')
    return projection(folder, meta, files, slot, counts, v.sha(folder/'completion.json'))


def projection(folder, meta, files, slot, counts, seal):
    calls = []
    for p in sorted(folder.glob('api-*.json')):
        record = v.read(p)
        msg = record['response']
        require(not any(c['message'].get('reasoning_content') for c in msg['choices']),
                'Unexpected private reasoning')
        obs = {k: msg[k] for k in ('choices', 'usage', 'model', 'created', 'system_fingerprint')
               if k in msg}
        obs['id'] = v.api.digest(msg['id'])
        calls.append(dict(request=v.api.digest(record['request']), response=obs,
                          seconds=record['ended']-record['started']))
    d = folder/'session'
    data = dict(schema='public-observation-1', provider='deepseek', model='deepseek-flash',
                token_ids=None, behavior_probabilities=None, exact_weights=None,
                seal=seal, slot=slot, task=meta,
                initial={name: f.read_bytes().decode() for name, f in files.items()},
                calls=calls, trace=v.read(d/'trace.json'), stop=v.read(folder/'stop.json'),
                public={f.name: receipt(v.read(f/'result.json')) for f in d.glob('public-*')},
                terminal=receipt(v.read(folder/'terminal.json')), audit=counts,
                seconds=v.read(folder/'elapsed.json')['seconds'],
                times={f.stem[5:]: v.read(f) for f in folder.glob('time-*.json')})
    if counts['submitted']:
        data['submission'] = (d/'submission'/meta['deliverable']).read_bytes().decode()
    replay(data)
    return data


def replay(data):
    slot, meta = data['slot'], data['task']
    name = meta['deliverable']
    require(data['schema']=='public-observation-1' and data['provider']=='deepseek'
            and data['model']=='deepseek-flash' and slot['task']==meta['task_id']
            and name==Path(name).name and name not in ('', '.', '..', 'spec.md')
            and set(data['initial'])=={'spec.md', name}
            and fingerprint(data['initial'][name])==slot['initial']
            and fingerprint(data['initial']['spec.md'])==slot['spec'], 'Material drift')
    limits = v.Limits(**slot['limits'])
    fired, seen, proposed = set(), set(), []
    tokens = cache = 0

    def send(i, request, timeout):
        nonlocal tokens, cache
        if slot['feedback']=='service_boundary_probe':
            from . import sideband
            request = sideband.request(request)
        elif slot['feedback']=='read_first_service_edge_v1':
            from . import service_scope
            request = service_scope.request(request)
        call = data['calls'][i-1]
        msg = call['response']
        require(v.api.digest(request)==call['request'] and msg['model']==data['model']
                and msg['id'] not in seen, 'Call drift')
        seen.add(msg['id'])
        prompt, _, total = v.api.metering(msg)
        hit = msg['usage'].get('prompt_cache_hit_tokens')
        require(type(hit) is int and 0<=hit<=prompt, 'Unverified cache count')
        tokens += total
        cache += hit
        proposed.extend((i, tokens, c['function']['name']) for c in v.api.calls(msg)[0])
        return msg

    def grade(src, dest, role):
        r = data['public'][dest.name]
        require(r['source_sha256']==v.sha(src) and role==r.get('evaluation_role','public')=='public'
                and dest.name not in fired, 'Public grade unbound')
        fired.add(dest.name)
        return r

    stop, audit = data['stop'], data['audit']
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {}
        for key, text in data['initial'].items():
            files[key] = root/key
            files[key].write_bytes(text.encode())
        s = v.start(root, meta, files, grade, limits)
        attach(s, slot)
        times = iter(stop['clock'])
        end = v.solve(s, send, lambda: next(times))
        require(next(times,None) is None and stop['clock']==sorted(stop['clock'])
                and s.trace==data['trace'] and fired==set(data['public'])
                and len(fired)==audit['tests']==stop['tests']==s.tests
                and audit['requests']==s.request==len(seen)==len(data['calls'])
                and audit['tokens']==tokens and end==stop['reason']==audit['stop']
                and s.actions==stop['actions']==audit['actions'] and audit['starts']==1,
                'Timeline drift')
        r = data['terminal']
        require(s.submitted==stop['submitted']==audit['submitted']==('submission' in data)
                and r['category']==audit['category'] and r['reward']==audit['reward'],
                'Terminal drift')
        timing = dict.fromkeys(fired, 'public')
        if s.submitted:
            require(fingerprint(data['submission'])==v.sha(s.out/'submission'/name)
                    ==r['source_sha256']==audit['source']
                    and r.get('evaluation_role','terminal')=='terminal', 'Submission drift')
            timing.update(terminal='terminal', reserved='heldout')
        else:
            require(r['reward'] is None and r['category']=='agent_incomplete', 'Missing file')
        require({k:z['role'] for k,z in data['times'].items()}==timing, 'Timing drift')

    events = []
    current, left = slot['initial'], limits.tests
    for action, (step, cost, tool) in zip(s.trace, proposed):
        obs = action['observation']
        z = dict(action=action['action_index'], request=step, tool=tool, tokens=cost,
                 delivered=action['observation_delivered'])
        if not action['executed']:
            z['reason'] = obs['reason']
        elif tool=='edit':
            current = fingerprint(action['action']['content'])
        elif tool=='test':
            z['status'] = obs['status']
            left -= 1
        events.append(dict(z, version=current, left=left))
    require(len(events)==s.actions, 'Unmapped tools')
    measures = behavior(events, slot['initial'], s.submitted, r['reward'])
    return {**slot, **audit, **measures, 'cache_tokens':cache, 'seconds':data['seconds'],
            'grade_seconds':sum(z['seconds'] for z in data['times'].values())}


def validate(folder, meta, files, grader, review, slot):
    """Verify raw observations, stored candidate bytes and replay before sealing."""
    d = folder/'session'
    end = v.read(folder/'stop.json')
    tests = set()
    edits = set()
    for e in v.read(d/'trace.json'):
        if not e['executed']:
            continue
        i = e['action_index']
        if e['action']['tool']=='test':
            name = f'public-{i:02d}'
            raw = review(grader,d/name,'public',e['observation']['source_sha256'])
            require(raw==v.read(d/name/'result.json'), 'Wrong public receipt')
            tests.add(name)
        elif e['action']['tool']=='edit':
            name = f"candidate-{i:02d}"+Path(meta['deliverable']).suffix
            require((d/name).read_bytes()==e['action']['content'].encode(),'Changed candidate')
            edits.add(name)
    require({p.name for p in d.glob('public-*')}==tests
            and {p.name for p in d.glob('candidate-*')}==edits, 'Orphan artifact')
    result = v.read(folder/'terminal.json')
    if end['submitted']:
        h = v.sha(d/'submission'/meta['deliverable'])
        require(review(grader,d/'terminal','terminal',h)==result and
                review(grader,folder/'reserved','heldout',h)==v.read(folder/'reserved.json'),
                'Incorrect evaluation')
    else:
        require(not any((folder/path).exists() for path in
                        ('reserved','reserved.json','session/submission','session/terminal')),
                'Unexpected grade')
    msgs = [v.read(f)['response'] for f in sorted(folder.glob('api-*.json'))]
    counts = dict(starts=1, requests=len(msgs), actions=end['actions'], tests=end['tests'],
                  submitted=end['submitted'], source=result.get('source_sha256'), stop=end['reason'],
                  reward=result['reward'], category=result['category'],
                  tokens=sum(v.api.metering(z)[2] for z in msgs),
                  server_models=sorted({z['model'] for z in msgs}))
    projection(folder,meta,files,slot,counts,None)
    return counts
