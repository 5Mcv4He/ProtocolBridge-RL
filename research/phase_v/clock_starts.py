"""Retrospective comparison, not a randomized intervention or additional model runs."""
from argparse import ArgumentParser
from collections import Counter
from itertools import combinations
import json
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import digest, freeze, require
from . import clock_cross, clock_release, clocked_entry, consume, rule_pairs

STARTS = ('design', 'scaffold', 'compound', 'shared_error')
MATCH = ('family', 'provider', 'model', 'feedback', 'limits', 'runtime', 'executor', 'file', 'joint')


def previous(root, pin, tasks):
    index = {}
    for row in consume.rows(root, pin, phase='V'):
        if row['study_role'] not in ('development', 'calibration') or row['task'] not in tasks:
            continue
        if row['origin'] not in STARTS[:-1]:
            continue
        tag = row['trial'].split('-')[-2]
        require(tag in ('pilot', 'round1', 'round2', 'round3', 'cal1', 'cal2', 'cal3'),
                'Unrecognized historical round')
        key = row['task'], row['origin'], 1 if tag=='pilot' else int(tag[-1])
        require(key not in index, 'Duplicate development slot')
        index[key] = row
    require(len(index)==9*len(tasks), 'Incomplete development matrix')
    return index


def matched(root, ledger):
    summary = consume.single(clock_release.table('summary'))
    added = list(consume.authenticated(ledger, summary['ledger']))
    bank = clocked_entry.qualified(channels=True)
    lookup = {item['key']:(slot, payload[-1][2]) for item,slot,payload in bank.catalog()}
    tasks = {lookup[r['problem']][1].name for r in added}
    require(len(added)==366 and len(tasks)==122, 'Wrong scope')
    old = previous(root, summary['parent'], tasks)
    for r in added:
        slot, device = lookup[r['problem']]
        require(r['task']=='clock_'+device.name and r['origin']==STARTS[-1] and
                r['spec']==fingerprint(rule_pairs.prompt(device)) and r['initial']==slot['initial'],
                'Different question')
        for origin in STARTS[:-1]:
            prior = old.pop((device.name, origin, r['wave']))
            require(all(r[k]==prior[k] for k in MATCH) and
                    prior['spec']==fingerprint(device.spec()) and
                    prior['initial']==fingerprint(device.source(origin)), 'Different controls')
            yield bank, slot, r, prior
    require(not old, 'Unmatched originals')


def evaluate(root, ledger, prefix):
    for bank, slot, r, prior in matched(root, ledger):
        verdict = None
        if prior['submitted']:
            folder = clock_release.DATA.parent/prior['study_role']/prior['window']
            path = folder/'records.jsonl'
            require(digest(path)==json.loads((folder/'seal.json').read_bytes())['evidence'],
                    'Changed transcript')
            doc = consume.single(d for d in consume.read(path) if d['slot']['trial']==prior['trial'])
            text = doc['submission']
            require(fingerprint(text)==prior['source'] and doc['audit']['reward']==prior['reward'],
                    'Historical source mismatch')
            verdict = clock_cross.grade(bank, slot, text, prefix)
        yield dict(trial=prior['trial'], source=prior['source'], shared=r['trial'], origin=prior['origin'],
                   raw=prior['reward'], current=prior['current_reward'], check=verdict)


def join(root, ledger, checks):
    for (_, _, r, prior), check in zip(matched(root, ledger), checks, strict=True):
        require(check['shared']==r['trial'] and check['trial']==prior['trial'] and
                check['source']==prior['source'] and check['raw']==prior['reward'] and
                check['origin']==prior['origin'] and check['current']==prior['current_reward'],
                'Misaligned replay')
        verdict = check['check']
        require((verdict is not None)==prior['submitted'] and
                (verdict['reward'] if verdict else None)==prior['current_reward'], 'Changed verdict')
        if prior['origin']==STARTS[0]:
            yield r
        yield dict(prior, wave=r['wave'], group=r['group'], problem=r['problem'])


def summarize(rows):
    # Index by contract first. Each pair has two different rules and one interface.
    cells = {}
    by_group = {}
    for r in rows:
        key = r['group'], r['problem'], r['origin'], r['wave']
        require(key not in cells and r['wave'] in (1, 2, 3) and r['origin'] in STARTS,
                'Duplicate or unknown slot')
        cells[key] = r
        by_group.setdefault(r['group'], set()).add(r['problem'])
    require(by_group and all(len(v)==2 for v in by_group.values()) and
            len(cells)==len(by_group)*24, 'Incomplete paired matrix')
    parents = {r['parent_trial'] for r in rows if r['origin']==STARTS[-1] and r['parent_trial']}
    stats = {}
    hits = {}
    for origin in STARTS:
        cohort = [r for r in rows if r['origin']==origin]
        totals = Counter(starts=len(cohort), submitted=sum(r['submitted'] for r in cohort),
                         binary=sum(r['current_reward'] is not None for r in cohort),
                         tokens=sum(r['tokens'] for r in cohort), raw=sum(r['reward']==1 for r in cohort),
                         success=sum(r['current_reward']==1 for r in cohort),
                         parents=sum(r['trial'] in parents for r in cohort))
        for group, problems in by_group.items():
            starts, scores = [], []
            for problem in sorted(problems):
                trials = [cells[group,problem,origin,w] for w in (1, 2, 3)]
                require(len({t['initial'] for t in trials})==1, 'Changing starter')
                starts.append(trials[0]['initial'])
                scores.append({t['wave'] for t in trials if t['current_reward']==1})
                hits[group,problem,origin] = len(scores[-1])
            a, b = scores
            totals['same_starter'] += int(starts[0]==starts[1])
            totals['paired'] += len(a & b)
            totals['paired_min'] += max(0, len(a)+len(b)-3)
            totals['paired_max'] += min(len(a), len(b))
            totals['each_sometimes'] += int(bool(a and b))
            totals['both_always'] += int(len(a & b)==3)
        stats[origin] = dict(totals)
    changes = {}
    for left, right in combinations(STARTS, 2):
        pairs = [(hits[g,p,left], hits[g,p,right]) for g in by_group for p in by_group[g]]
        changes[left+'_'+right] = dict(more=sum(b>a for a,b in pairs), fewer=sum(b<a for a,b in pairs),
                                       same=sum(b==a for a,b in pairs),
                                       both_perfect=sum(a==b==3 for a,b in pairs),
                                       both_sometimes=sum(a*b>0 for a,b in pairs))
    return dict(groups=len(by_group), arms=stats, changes=changes)


def report(rows):
    trials = {r['trial'] for r in rows}
    require(len(trials)==len(rows)==1464, 'Duplicate or missing trial')
    shared = [r for r in rows if r['origin']==STARTS[-1]]
    linked = {r['group'] for r in shared if r['parent_trial'] in trials}
    generated = {r['group'] for r in shared if not r['parent_trial']}
    require(not linked & generated, 'Inconsistent parentage')
    return dict(full=summarize(rows),
                no_direct_parent=summarize([r for r in rows if r['group'] not in linked]),
                other_failures=summarize([r for r in rows if r['group'] not in linked | generated]),
                by_role={role:summarize([r for r in rows if r['group'] in groups])
                         for role, groups in role_groups(shared).items()})


def role_groups(shared):
    groups = {}
    for r in shared:
        groups.setdefault(r['activity'], set()).add(r['group'])
    require(len(groups)==2 and sum(map(len,groups.values()))==61, 'Mixed roles in a pair')
    return groups


def reconcile(root, ledger, path, pin):
    rows = list(join(root, ledger, consume.authenticated(path, pin)))
    return dict(replay=pin, ledger=digest(ledger), **report(rows))


def build(root, ledger, prefix, out):
    out.mkdir(parents=True)
    path = out/'replay.jsonl'
    pin = freeze(path, evaluate(root, ledger, prefix))
    info = reconcile(root, ledger, path, pin)
    return freeze(out/'starts.jsonl', [info])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    for arg in ('root', 'ledger', 'prefix', 'out'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    print(build(args.root, args.ledger, args.prefix, args.out))
