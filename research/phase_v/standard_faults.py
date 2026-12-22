"""Separate reset-only from persistent sampled differences on the frozen Standard panel."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from subprocess import TimeoutExpired

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze, require
from verification_components.rtl_interface_v1 import ports
from . import catalog, preservation, reference, replay, suite, workbench


def episodes(vectors, n):
    rows = vectors.splitlines()
    require(n == len(rows) and n > 1 and rows[0][0] == '1'
            and all(row[0] in '01' for row in rows), 'Missing reset or truncated sequence')
    reset = {i for i, row in enumerate(rows) if row[0] == '1'}
    release = {i+1 for i in reset if i+1 < n} - reset
    require(reset and release and n > len(reset | release), 'Uninformative reset schedule')
    return reset, release


def classify(bad, reset, release):
    active = bad - reset
    if not bad:
        kind = 'clean'
    elif not active:
        kind = 'reset_only'
    elif not bad & reset:
        kind = 'active_only'
    else:
        kind = 'both'
    return dict(pattern=kind, differences=len(bad), during_reset=len(bad & reset),
                on_release=len(bad & release), later=len(active-release),
                first_reset=bool(bad and min(bad) in reset),
                map_digest=fingerprint(str(sorted(bad))))


def invert(material, width, trigger):
    """Perturb just the observed endpoint pins, without touching the state update."""
    tb, vectors, n = material
    tag = 'if(answer!==actual)'
    require(tb.count(tag) == 1 and trigger in ('rst','live'), 'Unknown monitor')
    gate = ('' if trigger == 'rst' else '!') + f'stimulus[{width-1}]'
    changed = f'({gate} ? ~actual : actual)'
    tb = tb.replace(tag, f'if(answer!=={changed})').replace('i,answer,actual);', f'i,answer,{changed});')
    return tb, vectors, n


def controls(device, src, material, prefix):
    _, vectors, n = material
    reset, _ = episodes(vectors, n)
    width = sum(w for w, _ in device.inputs + (device.outputs if device.observer else []))
    for mode, bad in [('clean',set()), ('rst',reset), ('live',set(range(n))-reset)]:
        fixture = material if mode == 'clean' else invert(material, width, mode)
        require(preservation.outcomes(prefix, fixture, src) == bad, 'Misclassified '+mode)


def replay_maps(original, current, prefix):
    tasks = {i['config']: i for i in suite.roster() if i.get('bank') in catalog.CLOCKED}
    source = {doc['slot']['trial']:doc for doc in replay.documents()}
    seen = set()
    for before, row in zip(original, current, strict=True):
        item = tasks.get(row['config'])
        if not item or not row['submitted']:
            continue
        trial = row['trial']
        doc = source.pop(trial)
        require(before['trial'] == trial and before['category'] in ('transition_mismatch','pass')
                and before['reward'] == doc['terminal']['reward']
                and doc['slot'] == dict(item['slot'], trial=trial)
                and row['source'] == fingerprint(doc['submission']), 'Mismatched archived delivery')
        engine = workbench.BANKS[item['bank']].engine
        device, = (d for d in engine.design.objects() if d.name == row['task'])
        require(device.inputs[0] == (1,'rst'), 'Unsupported initial pin')
        grade = engine.Grade(device, prefix)
        require(not grade.policy(doc['submission']) and suite.v.api.digest(grade.files) == row['verifier'],
                'Changed RTL admission or scorer')
        material = grade.steps.material(device, 'terminal')
        tb, vectors, n = material
        reset, release = episodes(vectors, n)
        if row['config'] not in seen:
            controls(device, ports.strip_comments(device.source(engine.design.LEGAL[0])), material, prefix)
            seen.add(row['config'])
        base = dict(trial=trial, key=item['key'], task=device.name, family=device.family,
                    observer=device.observer, source=row['source'], raw=before['reward'],
                    current=row['reward'], vectors=fingerprint(vectors), monitor=fingerprint(tb),
                    samples=n, reset=len(reset), release=len(release))
        try:
            bad = preservation.outcomes(prefix, material, ports.strip_comments(doc['submission']))
        except TimeoutExpired:
            yield dict(base, pattern='incomplete')
            continue
        require((not bad) == bool(before['reward']), 'Original pin verdict drift')
        yield dict(base, **classify(bad, reset, release))
    require(seen == set(tasks), 'A selected configuration lacks a scorable delivery')


def misses(current, maps):
    records = {m['trial']:m for m in maps}
    groups = defaultdict(list)
    for row in current:
        groups[row['config']].append(row)
    for config, group in sorted(groups.items()):
        require(len(group)==5 and len({x['trial'] for x in group})==5, 'Incomplete group')
        if any(x['reward']==1 for x in group):
            continue
        first = group[0]
        yield dict(key=first['panel_key'], config=config, task=first['task'], family=first['family'],
                   activity=first['activity'], origin=first['origin'], tokens=sum(x['tokens'] for x in group),
                   submitted=sum(x['submitted'] for x in group), failed=sum(x['reward']==0 for x in group),
                   categories=Counter(x['category'] for x in group), stops=Counter(x['stop'] for x in group),
                   trials=[x['trial'] for x in group],
                   patterns=Counter(records[x['trial']]['pattern'] for x in group if x['trial'] in records))


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out', type=Path)
    cli.add_argument('--prefix', type=Path, required=True)
    args = cli.parse_args()
    args.out.mkdir(parents=True)
    raw, revised, _ = reference.load()
    results = list(replay_maps(raw, revised, args.prefix))
    print(freeze(args.out/'maps.jsonl', results))
    print(freeze(args.out/'misses.jsonl', misses(revised, results)))
