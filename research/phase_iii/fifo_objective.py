"""F2, matched first-illegal-event and failure-class follow-up."""
from collections import Counter
from dataclasses import asdict
import json

from . import fifo_study as base, observe
from .exchange import require,v

ARMS = (*base.POLICIES,observe.FIFO)


def allocation():
    # Cross each condition with each policy in each block. Rotate position.
    items = list(base.trim.inventory())
    for repeat in range(3):
        for period in range(4):
            for j,(r,_) in enumerate(items):
                ix = (period+j+repeat)%4
                yield dict(trial=f'follow-{repeat}-{period}-{j}',arm='ALSO'[ix],block=repeat,
                           kind='fifo_exchange',task=base.trim.TASK,origin=r['parent_trial'],
                           condition=r['condition'],initial=r['initial'],spec=r['spec'],
                           limits=asdict(v.arm(4,'A')),feedback=ARMS[ix])


def audit(root):
    items = {k['condition']:files for k,files in base.trim.inventory()}
    slots = list(allocation())
    require(len(slots)==48 and {p.stem for p in root.glob('*.json')}==
            {s['trial'] for s in slots},'Incomplete follow-up')
    seen = set()
    for slot in slots:
        data = v.read(root/(slot['trial']+'.json'))
        require(data['slot']==slot and data['initial']==items[slot['condition']],'Wrong condition')
        for item in data['calls']:
            key = item['response']['id']
            require(key not in seen,'Repeated request')
            seen.add(key)
        row = base.verify(data)
        shown = Counter()
        for e in data['trace']:
            if not e['executed'] or not e['observation_delivered']:
                continue
            z = e['observation']
            if 'public_legality' in z:
                shown['location'] += 1
            if observe.FIFO in z:
                shown[z[observe.FIFO]] += 1
        yield dict(row,shown=shown,success=int(row['reward']==1))


def report(rows):
    result = {}
    for policy in ARMS:
        group = [r for r in rows if r['feedback']==policy]
        require(len(group)==12,'Unbalanced comparison')
        result[policy] = dict(base.summary(group),success=sum(r['success'] for r in group),
            delivered=sum((r['shown'] for r in group),Counter()),
            by_start={k:sum(r['success'] for r in group if r['origin']==k)
                      for k in sorted({r['origin'] for r in group})})
    return result


if __name__=='__main__':
    print(json.dumps(report(list(audit(base.ROOT.parent/'fifo-objective'))),indent=2))
