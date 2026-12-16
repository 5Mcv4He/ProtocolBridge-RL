"""Seal a single independently replayed interruption and find the next unopened slot.

Does not call a provider, rerun a trial, issue a grade or change a worker. An
external supervisor may continue the frozen matrix only after reconciliation.
"""
from pathlib import Path
import shutil

from research import cross_model_resume as resume
from research.cross_model_v1.episode import read, sha, save
from research.cross_model_v1.transport import require

c = resume.c


def bounded_ahb(row):
    """Both single-target profiles share the ANSI replay and exit-2 evidence contract."""
    return (row.get('kind') == 'generated' and row.get('family') == 'finite_ahb_apb_v1'
            and row.get('runtime') == 'environment.ahb_consumer_v3'
            and row.get('domain') in ('ahb_to_apb_v1', 'ahb_to_apb_banked_v1'))


def candidate(matrix, states, reviewed):
    """Only one new gap is allowed. Stop on nearby recurrences for the same service."""
    require(len(states) == len(matrix) and all(s in ('pending', 'sealed', 'review_required')
            for s in states), 'Invalid state vector')
    gaps = {slot['trial'] for slot, state in zip(matrix, states) if state == 'review_required'}
    require(set(reviewed) <= gaps and len(gaps - set(reviewed)) == 1, 'Expected one new interruption')
    key, = gaps - set(reviewed)
    index, = [i for i, slot in enumerate(matrix) if slot['trial'] == key]
    slot = matrix[index]
    same = [(s, state) for s, state in zip(matrix, states) if s['provider'] == slot['provider']]
    launched = [s for s, state in same if state != 'pending']
    require(launched[-1] == slot and all(state != 'pending' for _, state in same[:len(launched)]),
            'Not the frontier for this provider')
    require(not any(s['trial'] in reviewed for s in launched[-5:-1]), 'Repeated service interruption')
    return slot


def reconcile(home, registry, amendment, log, output):
    policy = home/'paired-policy.json'
    bundle = home/'bundle.json'
    directory = home/'primary'
    stops = home/'interruptions'
    previous = read(amendment)
    cfg = read(policy)
    h = sha(policy)
    require(not output.exists() and not (home/'pause-before-next').exists(), 'Already paused or reconciled')
    with c.exclusive(directory):
        require(sha(registry/'index.json')==cfg['index'] and read(directory/'policy.json')==cfg
                and cfg['bindings']==sha(bundle) and cfg['source_files']==c.code() and c.unchanged(cfg)
                and cfg['mode']=='paired' and directory.resolve()==Path(cfg['root']).resolve(),
                'Different campaign materials')
        freeze = dict(policy=h, code=resume.code(), **resume.cost_anchor(home/'read-phase'),
                      receipts={f.name:sha(f) for f in stops.glob('*.json')})
        require(previous == freeze and previous.get('active_provider')=='rejoin', 'Unmatched handoff')
        entries, matrix = c.inventory(registry)
        states = [c.inspect_trial(directory/s['trial'], s, h) for s in matrix]
        reviewed = {f.stem:read(f)['receipt'] for f in stops.glob('*.json')}
        slot = candidate(matrix, states, reviewed)
        key = slot['trial']
        row = entries[slot['condition']]
        folder = directory/key
        error = read(folder/'review-required.json')['error']
        rate_log = None
        if error == 'HTTPError':
            resume.rate.review(folder, log)
            rate_log = log
            expected = 'provider_rate_limit'
        else:
            require(error=='RuntimeError' and bounded_ahb(row),
                    'Unknown infrastructure failure')
            expected = read(folder/'session/trace.json')[-1]['observation']['category']
            require(expected in ('infrastructure_timeout','test_timeout'), 'Not a bounded timeout')
        checked = c.adapters.qualify(read(bundle))
        proof = resume.interrupt.audit(folder, slot, row, policy, bundle, checked, rate_log)
        require(proof['category']==expected and proof['reward'] is None and not proof['submitted']
                and len(proof['requests'])>0, 'Unverified interruption')
        reviewed[key] = proof['receipt']
        following = resume.next_slot(directory, matrix, h, reviewed, 'rejoin')
        if rate_log:
            dest = home/'rate-logs'/(key+'.log')
            require(not dest.exists(), 'Existing rate evidence')
            with dest.open('xb') as f:
                f.write(log.read_bytes())
            shutil.copystat(log, dest)
            require(resume.rate.review(folder,dest)==proof['refused'], 'Changed refusal receipt')
        path = stops/(key+'.json')
        save(path, proof)
        freeze['receipts'][path.name] = sha(path)
        save(output, freeze)
        return dict(interrupted=key, category=expected, following=following,
                    policy=h, previous=sha(amendment), next_amendment=sha(output))
