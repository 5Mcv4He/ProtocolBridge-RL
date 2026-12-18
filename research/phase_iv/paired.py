"""Secondary synthesis across observed sources, with one independent run per assigned arm."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
from random import Random
from statistics import mean

from .reader import require,load


def match(rows):
    grouped = defaultdict(dict)
    for r in rows:
        name = r['cohort']
        if not name.endswith('-budget') and name!='burst-scope':
            continue
        if r['feedback']!='category':
            continue
        cap = r['limits']['tests']
        require(cap in (2,4) and
                r['arm']==({2:'D',4:'A'} if name=='burst-scope' else {2:'T2',4:'T4'})[cap],
                'Unexpected arm')
        pair = grouped[name,r['condition']]
        require(cap not in pair,'More than one launch per arm')
        pair[cap] = r
    for (name,key),pair in grouped.items():
        require(set(pair)=={2,4},'Partial pair')
        a,b = pair[2],pair[4]
        require(all(a[k]==b[k] for k in ('model','provider','task','start','spec','origin',
                                         'family','file','activity','feedback')) and
                dict(a['limits'],tests=4)==b['limits'],'Other variable changed')
        yield name.split('-')[0],a,b


def contrast(row):
    return dict(raw=row['reward']==1,eligible=row['candidate'],submitted=row['submitted'],
                unseen=row['untested'],chain=row['candidate'] and row['repair'],
                incomplete=row['reward'] is None,reported_tokens=row['tokens'])


def sensitivity(effects):
    # Condition on these sources. Resample whole contracts within each source.
    sources = sorted(effects)
    xs = [list(effects[s]) for s in sources]
    rng = Random(902217)
    draws = sorted(mean(mean(rng.choices(values,k=len(values))) for values in xs)
                   for _ in range(4000))
    return dict(equal_sources=round(mean(map(mean,xs)),6),
                conditional_range=[round(draws[k],6) for k in (100,3899)],
                drop_source={s:round(mean(mean(effects[t]) for t in sources if t!=s),6)
                             for s in sources if len(sources)>1})


def audit(rows):
    arms = {2:Counter(),4:Counter()}
    pairs = defaultdict(lambda:defaultdict(list))
    for name,a,b in match(rows):
        low,high = contrast(a),contrast(b)
        arms[2].update(low)
        arms[4].update(high)
        pairs[name][a['task']].append({k:high[k]-low[k] for k in low})
    counts = {s:sum(map(len,g.values())) for s,g in pairs.items()}
    require(counts==dict(stereo=60,pixel=56,scan=56,page=56,pin=32,burst=56),'Incomplete coverage')
    estimates = {}
    for k in arms[2]:
        effects = {s:[mean(d[k] for d in obs) for obs in g.values()] for s,g in pairs.items()}
        estimates[k] = dict(sensitivity(effects),
                            by_source={s:round(mean(v),6) for s,v in effects.items()})
    return dict(pairs=counts,arms=arms,differences=estimates)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('bundle',type=Path)
    cli.add_argument('--sha256',required=True)
    args = cli.parse_args()
    print(json.dumps(audit([r for r,d in load(args.bundle,args.sha256)]),indent=2,sort_keys=True))
