"""Reconstruct the trace census and query weak conditions without pooling model environments."""
from collections import Counter,defaultdict
from argparse import ArgumentParser
import json

from research.phase_vi.assets import require
from .archive import load
from .atlas import stats


def atlas():
    rows = list(load('atlas'))
    other = list(load('other'))
    keys = {x['key'] for x in rows+other}
    require(len(keys)==len(rows)+len(other), 'Duplicated episode')
    require(all(r['submitted'] or r['reward'] is None for r in rows),'Decision without submission')
    counts = Counter('unknown' if not r.get('known',True) else
                     'null' if r['reward'] is None else 'pass' if r['reward']==1 else 'fail'
                     for r in rows+other)
    return rows,dict(records=len(keys), without_trace=len(other), raw=counts, trace_side=stats(rows))


def matrix(rows, fields):
    groups = defaultdict(list)
    for r in rows:
        for skill in r['skills'] if 'skill' in fields else [None]:
            groups[tuple(skill if k=='skill' else r[k] for k in fields)].append(r)
    for key, group in groups.items():
        yield dict(zip(fields,key)),stats(group)


def priority(rows, limit=20):
    # One per family, separated by historical service condition. Do not schedule API calls.
    bins = defaultdict(list)
    for x in rows:
        if x['state'] not in ('paused','archived','reserved') and 'environment' not in x['flags']:
            bins[x['condition']].append(x)
    options = []
    for key, items in bins.items():
        n = len(items)
        passed = sum(x['reward']==1 for x in items)
        eligible = [x for x in items if x['reward']==0]
        if n<3 or passed or len(eligible)<2:
            continue
        r = eligible[0]
        options.append(dict(stage=r['stage'],model=r['model'],task=r['task'],family=r['family'],
            condition=key,example=r['key'],starts=n,failed=len(eligible),null=n-len(eligible),
            mechanism=Counter(x['category'] for x in eligible).most_common(1)[0][0],
            retested=sum(x['retested_change'] for x in items)))
    seen = set()
    for item in sorted(options,key=lambda r:(-r['retested'],-r['failed'],r['condition'])):
        if item['family'] in seen:
            continue
        seen.add(item['family'])
        yield item
        if len(seen)>=limit:
            break


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('--by',nargs='+',choices='stage family activity model feedback origin arm budget skill lineage role state condition category first domain'.split())
    cli.add_argument('--weak',action='store_true')
    cli.add_argument('--trial')
    args = cli.parse_args()
    rows, report = atlas()
    if args.trial:
        result = [r for r in rows if r['key']==args.trial]
    elif args.weak:
        result = priority(rows)
    elif args.by:
        result = matrix(rows,list(dict.fromkeys(['stage','model',*args.by])))
    else:
        result = [report]
    for row in result:
        print(json.dumps(row,ensure_ascii=False))
