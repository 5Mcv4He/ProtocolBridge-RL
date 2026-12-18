"""Offline audit of new cohorts. Preserve family, intervention, and parent boundaries."""
import argparse
from collections import Counter
import json
from random import Random
from . import dataset, efficiency, study
from .audit import require
from .report import buckets,load

FACTORIAL=('pilot','block1','block2','spool','repeat')
OTHER=('pin','hold','focus','trim')
ALL=FACTORIAL+OTHER
RELEASE=FACTORIAL+('pin','hold')
METRICS=('success','untested','repair','tokens','grade_seconds')
CONTRASTS=('tests','status','interaction')


def resample(rows, draws=2000):
    """All repeated sessions and all four cells travel with each sampled group."""
    groups=buckets(rows,'group')
    by_group=[]
    for cluster in groups.values():
        effects=study.paired(cluster)
        by_group.append((len(buckets(cluster,'condition')),effects))
    k=len(by_group)
    if k<2:
        return None
    rng=Random(20261218)
    indexes=[rng.choices(range(k),k=k) for _ in range(draws)]
    out={}
    for metric in METRICS:
        intervals={}
        for factor in CONTRASTS:
            values=[(n,n*effect[metric][factor]) for n,effect in by_group]
            def avg(indices):
                return sum(values[i][1] for i in indices)/sum(values[i][0] for i in indices)
            omit=[avg([j for j in range(k) if j!=i]) for i in range(k)]
            empirical=sorted(avg(idx) for idx in indexes)
            intervals[factor]=dict(omit_range=[min(omit),max(omit)],
                                   resampled_middle_95=[empirical[draws//40],empirical[-1-draws//40]])
        out[metric]=intervals
    return out


def contrast(rows):
    by_arm={}
    for label,cell in buckets(rows,'arm').items():
        by_arm[label]=dict(n=len(cell),submitted=sum(r['submitted'] for r in cell),
                           success=sum(r['reward']==1 for r in cell),
                           binary=sum(r['reward'] is not None for r in cell),
                           untested=sum(r['submitted_untested'] for r in cell),
                           repair=sum(r['repair_opportunity_chain'] for r in cell),
                           tokens=sum(r['tokens'] for r in cell))
    conditions=buckets(rows,'condition')
    for group in conditions.values():
        require(len({z['group'] for z in group})==1 and
                len({z['limits']['tests']-2*int(z['arm'] in 'BD') for z in group})==1,
                'Unmatched condition or origin')
    return dict(arms=by_arm,n=len(rows),conditions=len(conditions),
                groups=len(buckets(rows,'group')),equal_condition=study.paired(rows),
                sensitivity=resample(rows))


def report(names=RELEASE):
    require(len(set(names))==len(names)>0 and set(names)<=set(ALL),'Unknown or repeated cohort')
    primary,_=load()
    catalogue=dataset.catalogue(primary)
    senders={r['keep_together'] for r in primary if r['family']=='finite-uart-task-v1'}
    require(len(senders)==1,'Sender lineage drift')
    trials=set()
    requests=set()
    totals=Counter()
    cohorts={}
    treatments=[]
    intervals=[]
    for name in names:
        root=study.ROOT/name
        items=list(map(json.loads,(study.ROOT/(name+'-timing.jsonl')).read_text().splitlines()))
        stats=efficiency.report(root,items)
        cohorts[name]=dict(stats['total'],peak_cny=stats['estimated_peak_cny'])
        for k,x in cohorts[name].items():
            if type(x) in (int,float) and not k.startswith('tokens_per_'):
                totals[k]+=x
        for item in items:
            intervals.extend(item['times'])
        for row in study.review(root):
            trial=row['trial']
            doc=study.v.read(root/(trial+'.json'))
            require(trial not in trials,'Duplicate trial')
            trials.add(trial)
            for q in doc['requests']:
                key=q['response']['id']
                require(key and key not in requests,'Duplicate request identity')
                requests.add(key)
            if name in FACTORIAL:
                origin=next(iter(senders)) if name=='spool' else catalogue[row['condition']]['keep_together']
                treatments.append(dict(row,group=origin,cohort=name))
    require(len(trials)==totals['n'] and len(requests)==totals['requests'],'Trial drift')
    blocks={}
    for label,pool in [('factorial',treatments),('before_repeat',[r for r in treatments if r['cohort']!='repeat'])]:
        if pool:
            blocks[label]=contrast(pool)
    return dict(cohorts=cohorts,totals=totals,grading=efficiency.split(intervals),**blocks)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cohort',action='append',choices=ALL)
    args=p.parse_args()
    print(json.dumps(report(args.cohort or RELEASE),indent=2))
