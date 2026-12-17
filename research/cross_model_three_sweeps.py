"""Find conditions with different outcomes over three matched attempts, excluding holds."""
import argparse
from collections import Counter, defaultdict

from research import cross_model_checkpoint as ck
from research.cross_model_repeatability import SERVICES, pairing
from research.cross_model_sweeps import distribution
from research.cross_model_v1.transport import require

# The first Qwen request refused during checker calibration used one start.
# Exclude the subsequent out-of-budget primary slot from matched inference,
# even though it was audited. Preserve the raw result in the full inventory.
REVIEW = 'qwen-d67b939fb7b7318fa95d-03'


def classify(matrix, records, holds):
    distribution(matrix, records)
    require(len({s['trial'] for s in matrix})==len(matrix) and set(holds)<=set(records),
            'Duplicate or unknown trial')
    groups = defaultdict(dict)
    for s in matrix:
        groups[s['condition']][s['repeat'],s['provider']] = s
    counts, families, bases = Counter(), defaultdict(Counter), defaultdict(Counter)
    rows = []
    for key, slots in sorted(groups.items()):
        require(set(slots)=={(i,p) for i in (1,2,3) for p in SERVICES}
                and all(len({s[f] for s in slots.values()})==1 for f in ('base','family','task')),
                'Expected three matched repetitions')
        task = slots[1,SERVICES[0]]
        ids = [slots[i,p]['trial'] for i in (1,2,3) for p in SERVICES]
        pairs = [pairing(*(records.get(k) for k in ids[i:i+2])) for i in range(0,6,2)]
        excluded = sorted(set(holds).intersection(ids))
        if excluded:
            result = 'review'
        elif 'pending' in pairs:
            result = 'incomplete'
        elif 'unresolved' in pairs:
            result = 'unresolved'
        elif len(set(pairs))==1:
            result = pairs[0]
        else:
            result = 'variable'
        labels = Counter({result:1})
        if result=='variable':
            for p in SERVICES:
                if len({records[slots[i,p]['trial']]['reward'] for i in (1,2,3)})>1:
                    labels[p+'_changed'] += 1
            if set(SERVICES)<=set(pairs):
                labels['direction_changed'] += 1
        counts.update(labels)
        bases[task['base']].update(labels)
        families[task['family']].update(labels)
        rows.append(dict(condition=key,base=task['base'],task=task['task'],family=task['family'],
                         outcomes=pairs,status=result,review=excluded))
    return dict(counts=counts,by_base=dict(bases),by_family=dict(families),conditions=rows)


def report(n):
    folder = ck.HOME/'paired-study'
    data = ck.verify(folder,n)
    entries, matrix = ck.campaign.inventory(ck.HOME/'registry')
    require(matrix[842]['trial']==REVIEW and set(data['results'])=={s['trial'] for s in matrix[:n]},
            'Unmatched review position')
    slots = [dict(s,base=entries[s['condition']]['base'],family=entries[s['condition']]['family'])
             for s in matrix]
    return dict(inventory=ck.sha(folder/f'inventory-{n:04d}.json'),
                **classify(slots,data['results'],{REVIEW}))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('n',type=int)
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    result = report(args.n)
    path = ck.HOME/'paired-study'/f'three-sweeps-{args.n:04d}.json'
    if args.write:
        ck.dump(path,result)
    else:
        require(ck.read(path)==result,'Three-sweep evidence changed')
    print(result['counts'])
