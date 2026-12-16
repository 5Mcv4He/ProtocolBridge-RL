"""Compare independent sessions on the same condition. No heldout labels or trial selection."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

from research import cross_model_checkpoint as ck
from research.cross_model_sweeps import distribution
from research.cross_model_v1.transport import require

SERVICES = ('deepseek', 'qwen')


def outcome(row):
    if row is None:
        return 'pending'
    if not row['reviewed']:
        return 'interrupted'
    if row['reward'] is None:
        return 'null'
    return 'pass' if row['reward'] else 'fail'


def pairing(left, right):
    if left is None or right is None:
        return 'pending'
    if left['reward'] is None or right['reward'] is None:
        return 'unresolved'
    if left['reward']==right['reward']:
        return 'both_pass' if left['reward'] else 'both_fail'
    return SERVICES[0] if left['reward'] else SERVICES[1]


def compare(matrix, records, first, later):
    """Count one transition per condition, without treating null as a loss."""
    require(0 < first < later, 'Invalid repeat comparison')
    distribution(matrix, records)
    require(len({s['trial'] for s in matrix})==len(matrix), 'Aliased trial')
    tasks = defaultdict(dict)
    for s in matrix:
        if s['repeat'] in (first, later):
            tasks[s['condition']][s['repeat'],s['provider']] = s
    require(tasks, 'Empty comparison')
    counts = Counter()
    changes = Counter()
    services = {name:Counter() for name in SERVICES}
    families = defaultdict(Counter)
    bases = defaultdict(Counter)
    rows = []
    for key, slots in sorted(tasks.items()):
        require(len(slots)==4 and all(len({s[k] for s in slots.values()})==1
                for k in ('task','base','family')), 'Condition drift')
        anchor = slots[first,SERVICES[0]]
        def pair(number):
            return [records.get(slots[number,name]['trial']) for name in SERVICES]
        a, b = pair(first), pair(later)
        before, after = pairing(*a), pairing(*b)
        changes[before+'/'+after] += 1
        events = Counter(conditions=1,started_later=sum(r is not None for r in b),
                         both_started_later=int(after!='pending'))
        if 'pending' not in (before, after) and 'unresolved' not in (before, after):
            events['four_binary'] += 1
            events['same_paired_outcome' if before==after else 'changed_paired_outcome'] += 1
            if before in SERVICES:
                events['initial_difference'] += 1
                events['same_direction' if before==after else
                       'opposite_direction' if after in SERVICES else 'became_tie'] += 1
        shared = {}
        for name, x, y in zip(SERVICES,a,b):
            sums = services[name]
            sums[outcome(x)+'/'+outcome(y)] += 1
            binary = all(r and r['reward'] is not None for r in (x,y))
            if binary:
                sums['binary_in_both'] += 1
                sums['changed_binary'] += int(x['reward']!=y['reward'])
            same = None
            if all(r and r['reviewed'] and r['submitted'] for r in (x,y)):
                require(x['source'] and y['source'], 'Submitted file missing')
                same = x['source']==y['source']
                sums['two_submissions'] += 1
                sums['same_file'] += int(same)
                if same and binary and x['reward']!=y['reward']:
                    sums['same_file_conflicting_rewards'] += 1
            shared[name] = same
        counts.update(events)
        families[anchor['family']].update(events)
        bases[anchor['base']].update(events)
        rows.append(dict(condition=key,base=anchor['base'],family=anchor['family'],task=anchor['task'],
                         before=before,after=after,same_submitted_bytes=shared,
                         trials={name:[slots[i,name]['trial'] for i in (first,later)] for name in SERVICES}))
    return dict(repeats=[first,later],counts=counts,changes=changes,by_model=services,
                by_family=dict(families),by_base=dict(bases),conditions=rows)


def report(folder, n, later):
    require(later in (2,3), 'Unknown repeat')
    data = ck.verify(folder,n)
    entries, matrix = ck.campaign.inventory(ck.HOME/'registry')
    matrix = [dict(s,base=entries[s['condition']]['base'],family=entries[s['condition']]['family'])
              for s in matrix]
    require(set(data['results'])=={s['trial'] for s in matrix[:n]},'Mismatched prefix')
    return dict(inventory=ck.sha(folder/f'inventory-{n:04d}.json'),
                **compare(matrix,data['results'],1,later))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('n',type=int)
    parser.add_argument('--later',type=int,choices=(2,3),default=2)
    parser.add_argument('--directory',type=Path,default=ck.HOME/'paired-study')
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    findings = report(args.directory,args.n,args.later)
    if args.write:
        ck.dump(args.directory/f'repeats-1-{args.later}-{args.n:04d}.json',findings)
    print(findings['counts'],findings['by_model'])
