"""Select both successes and failures for pin-level cross-tool review, outside the agent."""
from collections import defaultdict

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import read, require
from . import boundary_checks, channel_change, clock_rollover, clocked_audit, clock_wave, rule_response

sim = channel_change.sim


def sample(rows):
    """First discriminated negative and positive in each family, plus all same-byte gaps."""
    covered = set()
    for row in sorted(rows, key=lambda x:x['trial']):
        key = row['family'], row['reward']
        if row['reward'] is None or row['category']=='compile_error':
            continue
        first = row['cross']['final']['assigned']['checks'][0]
        if row['public_gap'] or (key not in covered and
                  (row['reward']==1 or first=='transition_mismatch')):
            covered.add(key)
            yield row


def benches(row, params):
    _, bank, device, p, q = params
    grade = bank.engine.Grade(device)
    checks = row['cross']['final']['assigned']['checks']
    if row['reward']==1 or checks[0]=='transition_mismatch':
        yield 'terminal', sim.edge_audit.separate(grade.steps.material(device,'terminal'))
    elif checks[1]=='transition_mismatch':
        yield 'heldout', sim.edge_audit.separate(grade.steps.material(device,'heldout'))
    elif device.name in channel_change.targets() and len(checks)==6:
        yield 'channel', channel_change.material(device.name)
    elif device.name in boundary_checks.targets():
        yield 'boundary', boundary_checks.material(device.name, expanded=True)
    else:
        for i, pair in enumerate(rule_response.stimuli(bank,p,q)):
            yield 'contrast'+str(i), pair[row['cross']['side']]


def examples(rows, folder, prefix):
    index = {i['key']:p[-1] for i, _, p in clock_wave.clocked_entry.qualified(channels=True).catalog()}
    docs = defaultdict(dict)
    for row in sample(rows):
        t = row['trial']
        if t==clock_rollover.TRIAL:
            continue  # Both a short witness and the full 216-program check follow.
        key = row['batch']
        if key not in docs:
            docs[key] = {d['slot']['trial']:d for d in read(folder/key/'records.jsonl')}
        doc = docs[key][t]
        params = index[row['problem']]
        _, bank, device, _, _ = params
        text = doc['submission']
        require(doc['slot']['spec']==row['spec'] and fingerprint(text)==row['source']
                and doc['audit']['reward']==row['reward'], 'Industrial source mismatch')
        for label,mat in benches(row,params):
            result = sim.run(bank,device,mat,text,prefix)
            if result['status']=='pass' and not row['reward']:
                continue
            require(bool(row['reward'])==(result['status']=='pass'), 'Check the original judge')
            info = dict(task=device.name, family=device.family, trial=t, control=t, stage=label,
                        source=result['rtl'], delivery=row['source'], vectors=result['vectors'],
                        bench=result['bench'],length=result['length'],expect=sim.observation(result))
            yield info,mat,sim.ports.strip_comments(text)
            break
        else:
            raise ValueError('No failing witness for '+t)
    yield from clock_rollover.examples(folder)


def verify(info,result):
    channel_change.verify(info,result)


def verify_set(rows,folder,prefix,receipts):
    jobs = []
    sampled = set()
    times = defaultdict(float)
    for (info,mat,rtl),rec in zip(examples(rows,folder,prefix), receipts, strict=True):
        for ev in clocked_audit.check_event(info,rec):
            times[ev['tool']] += ev['seconds']
        for k in ('compile','run'):
            require(len(rec[k+'_sha256'])==64, 'No log digest')
        verify(info,sim.challenge.simulate(prefix,mat,rtl))
        if 'trial' in info:
            sampled.add(info['trial'])
        if info.get('delivery')==clock_rollover.BASE:
            sampled.add(clock_rollover.TRIAL)
        jobs.append(info)
    chosen = [r for r in rows if r['trial'] in sampled]
    require(sampled=={r['trial'] for r in sample(rows)}, 'Incomplete industrial review')
    return dict(compiles=len(jobs), simulations=len(jobs), seconds=dict(times), reviewed=len(sampled),
                unique=len({r['source'] for r in chosen}), success=sum(r['reward'] for r in chosen),
                families=len({r['family'] for r in chosen}), public_gaps=sum(r['public_gap'] for r in chosen))
