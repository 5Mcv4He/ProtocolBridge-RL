"""Aggregate role-specific timing without publishing independent inputs or private outcomes."""
import argparse
from collections import Counter
import json
from math import isfinite
from . import study,effects
from .audit import require
from .report import buckets

ROLES=('public','terminal','heldout')
PARTS=('compile','simulation','static_timing')


def validate(item, record):
    require(item['trial']==record['slot']['trial'] and item['seal']==record['seal'],
            'Receipt mismatch')
    observed={}
    for timing in item['times']:
        name=timing['call']
        role=timing['role']
        require(role in ROLES and name not in observed and
                ((role=='public' and name in record['public'] and
                  record['public'][name].get('stage')!='before_grade') or
                 (role!='public' and record['audit']['submitted'] and
                  name==('reserved' if role=='heldout' else 'terminal'))),'Unbound role')
        require(set(timing)=={'role','call','duration','remote',*PARTS},'Unexpected timing field')
        require(all(isfinite(x) and x>=0 for x in [timing['duration'],timing['remote'] or 0]+
                    [t for p in PARTS for t in timing[p]]),'Invalid timing')
        observed['time-'+name]=dict(role=role,seconds=timing['duration'])
    require(observed==record['grade_times'],'Timing mismatch')


def split(times):
    out=dict(calls=len(times),seconds=sum(x['duration'] for x in times))
    for k in PARTS:
        intervals=[t for x in times for t in x[k]]
        out[k]=dict(reported=len(intervals),seconds=sum(intervals))
    jobs=[x for x in times if x['remote'] is not None]
    out['durable_jobs']=dict(count=len(jobs),seconds=sum(x['remote'] for x in jobs),
                             surrounding_seconds=sum(x['duration']-x['remote'] for x in jobs))
    return out


def report(root,items):
    rows=study.review(root)
    require([z['trial'] for z in items]==sorted(x['trial'] for x in rows),'Study coverage drift')
    tokens=full=discount=0
    seen=set()
    for item in items:
        doc=study.v.read(root/(item['trial']+'.json'))
        validate(item,doc)
        for q in doc['requests']:
            resp=q['response']
            require(resp['id'] not in seen,'Duplicate response')
            seen.add(resp['id'])
            a,b,t=study.v.api.metering(resp)
            hit=resp['usage'].get('prompt_cache_hit_tokens',0)
            require(0<=hit<=a,'Bad cache counts')
            tokens+=t
            full+=2*a+8*b
            discount+=2*(a-hit)+0.04*hit+8*b
    expected=study.v.read(root/'design.json')['usage']
    require(tokens==expected['tokens'] and full==expected['undiscounted_micro_cny']
            and round(discount)==expected['peak_estimate_micro_cny'],'Unreconciled usage')
    times=[z for item in items for z in item['times']]
    summary=effects.summarize(rows)
    require(len(times)==summary['public_grades']+2*summary['submitted'],'Missing timing')
    ratios={}
    for metric in ('binary','successes','repairs'):
        n=summary[metric]
        ratios[metric]=dict(count=n,per_hour=n*3600/summary['seconds'],
                            estimated_cny=discount/1e6/n if n else None,
                            tokens=tokens/n if n else None)
    return dict(total=summary,grade=split(times),
                by_role={k:split(group)for k,group in buckets(times,'role').items()},
                estimated_peak_cny=discount/1e6,uncached_peak_cny=full/1e6,
                invoice=None,per_event=ratios)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cohort',choices=['pilot','block1','block2','spool','pin','repeat','hold','focus','trim'])
    opt=p.parse_args()
    records=study.ROOT/(opt.cohort+'-timing.jsonl')
    print(json.dumps(report(study.ROOT/opt.cohort,
                            list(map(json.loads,records.read_text().splitlines()))),indent=2))
