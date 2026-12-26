"""Compare paired interventions by object without promoting repeated prompts to new sources."""
from collections import defaultdict
import argparse
import json
from .qualification import files
from .review import paired_difference
from research.phase_vi.assets import require,pin


def compare(before,after,rows,field=False):
    arms={(str(seed),k) for seed in (712,942) for k in ('single','together')}

    def index(batch):
        by={}
        for run in batch:
            _,seed,k=run['run'].split('-')
            require((seed,k) in arms and (seed,k) not in by,'Missing or duplicated arm')
            group=by[seed,k]={}
            for t,y,g in zip(rows,run['result']['rows'],run['grade']['rows'],strict=True):
                key=t['id']
                require(key==g['id']==y['id'] and key not in group and pin(y['text'].strip())==g['source'],
                        'Unmatched file')
                group[key]=g['category']=='pass'
        require(set(by)==arms,'Missing seed')
        return by

    left=index(before)
    right=index(after)
    buckets=defaultdict(list)
    for t in rows:
        a,b,d=t['id'].split('/')
        obj,tag=(a,d) if field else (b,a)
        for seed,k in sorted(arms):
            buckets[tag].append(dict(group=obj,seed=seed,k=k,id=t['id']))
    metrics={}
    for tag,items in buckets.items():
        def take(side):
            return [side[r['seed'],r['k']][r['id']] for r in items]
        a,b=take(left),take(right)
        m=paired_difference(items,a,b)
        require(sum(a)+m['won']-m['lost']==sum(b),'Inconsistent pairs')
        metrics[tag]=dict(n=len(items),before=sum(a),after=sum(b),**m)
    return metrics


def report():
    from . import reorder,two_fields
    return dict(recombined=compare(files('reorder'),files('vary'),reorder.data()['test']),
                distinct_fields=compare(files('different'),files('revised'),two_fields.data()['test'],True))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json',action='store_true')
    args=parser.parse_args()
    doc=report()
    if args.json:
        print(json.dumps(doc,sort_keys=True,indent=2))
    else:
        for name,items in doc.items():
            print(name)
            print('condition     before    after   won   lost    macro    omit-one range')
            for tag,v in items.items():
                lo,hi=v['omit_one']
                print(f"{tag:12} {v['before']:3}/{v['n']:<3} {v['after']:3}/{v['n']:<3} "
                      f"{v['won']:4} {v['lost']:6} {v['macro']:+8.1%}    {lo:+.1%} .. {hi:+.1%}")
