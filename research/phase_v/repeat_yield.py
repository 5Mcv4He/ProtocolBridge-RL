"""Which Standard successes could a public-only selector actually deliver? No service calls."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import permutations
from math import comb, perm
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze, require
from . import consume, containment, reference, replay, suite
from .snapshots import BOUNDARIES as SNAPSHOT


def visible_pass(doc):
    """Use only the exact submitted bytes and public observations the solver received."""
    if not doc['audit']['submitted']:
        return False
    version = doc['slot']['initial']
    submitted = fingerprint(doc['submission'])
    for e in doc['trace']:
        if not e['executed']:
            continue
        action = e['action']
        if action['tool'] == 'edit':
            version = fingerprint(action['content'])
        elif (action['tool'] == 'test' and version == submitted
              and e['observation_delivered'] and e['observation']['status'] == 'PASS'):
            return True
    return False


def panel(root, identities, version=SNAPSHOT):
    rows = list(consume.rows(root, version.current, phase='V', study_role='standard'))
    index = {x['trial']: x for x in rows}
    pin = containment.metadata(SNAPSHOT)['identities']
    ids = {r['trial']: r for r in consume.authenticated(identities, pin) if r['trial'] in index}
    plan = {s['trial']: i['config'] for i, s in suite.schedule(suite.roster())}
    require(len(index) == len(rows) and set(index) == set(ids) == set(plan), 'Missing Standard slots')
    seen = set()
    for doc in replay.documents():
        trial = doc['slot']['trial']
        row, identity = index[trial], ids[trial]
        require(trial not in seen and row['config'] == identity['config'] == plan[trial]
                and row['submitted'] == doc['audit']['submitted']
                and row['source'] == identity.get('delivery') and row['joint'] == identity['joint']
                and row['reward'] == identity['reward'] == doc['audit']['reward'],
                'Incompatible identity or trial')
        seen.add(trial)
        if row['submitted']:
            require(row['source'] == fingerprint(doc['submission']), 'Changed submission')
        passed = visible_pass(doc)
        require(passed == (row['delivered_public_status'] == 'PASS'), 'Visibility mismatch')
        row.update(visible=passed, identity=identity)
    require(seen == set(plan), 'Incomplete archive')
    return [index[t] for t in plan]


def select(signals, prefer_pass):
    """Return chosen position and starts consumed. Never accept private grades as inputs."""
    fallback = None
    for n, (submitted, passed) in enumerate(signals):
        if submitted:
            if not prefer_pass or passed:
                return n, n+1
            if fallback is None:
                fallback = n
    return fallback, len(signals)


def measure(groups, k, ordered):
    counts = Counter()
    for group in groups:
        require(1 <= k <= len(group), 'Insufficient starts')
        orders = [group[:k]] if ordered else permutations(group, k)
        hits = 0
        for seq in orders:
            counts['orders'] += 1
            signals = [(r['submitted'], r['visible']) for r in seq]
            hits += any(r['current_reward'] == 1 for r in seq)
            for key, prefer in [('first', False), ('public', True)]:
                idx, used = select(signals, prefer)
                counts[key+'_starts'] += used
                counts[key+'_tokens'] += sum(r['tokens'] for r in seq[:used])
                counts[key+'_submitted'] += idx is not None
                counts[key+'_success'] += idx is not None and seq[idx]['current_reward'] == 1
            counts['all_tokens'] += sum(r['tokens'] for r in seq)
        if not ordered:
            n = len(group)
            misses = sum(r['current_reward'] != 1 for r in group)
            require(hits * comb(n, k) == (comb(n, k)-comb(misses, k)) *
                    perm(n, k), 'pass@k cross-check')
        counts['any_success'] += hits
    return dict(counts, k=k)


def report(rows, version=SNAPSHOT):
    groups = defaultdict(list)
    for r in rows:
        groups[r['config']].append(r)
    require(groups and all(len(g)==5 and len({x['identity']['input'] for x in g})==1
                           for g in groups.values()), 'Expected five identical problems')
    correct = [r for r in rows if r['current_reward'] == 1]

    def unique(data):
        return {key: len({r['identity'][key] for r in data if key in r['identity']})
                for key in ('problem','input','initial','contract','template','joint','delivery','label')}

    return dict(panel=suite.PIN, formal=reference.INDEX, ledger=version.current,
                identities=containment.metadata(SNAPSHOT)['identities'],
                starts=len(rows), submitted=sum(x['submitted'] for x in rows),
                successes=len(correct), public_pass=sum(x['visible'] for x in rows),
                public_correct=sum(x['visible'] for x in correct),
                distinct=unique(rows), distinct_correct=unique(correct),
                group_sizes=sorted(Counter(x['joint'] for x in rows).values(), reverse=True),
                **{key: [measure(groups.values(), k, ordered) for k in (1, 2, 3, 5)]
                   for key, ordered in [('scheduled', True), ('permutations', False)]})


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    for key in ('root', 'identities', 'out'):
        cli.add_argument(key, type=Path)
    cli.add_argument('--channels', action='store_true')
    args = cli.parse_args()
    from .snapshots import CHANNELS
    version = CHANNELS if args.channels else SNAPSHOT
    print(freeze(args.out, [report(panel(args.root, args.identities, version), version)]))
