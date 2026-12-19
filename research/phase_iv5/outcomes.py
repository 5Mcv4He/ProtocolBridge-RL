"""Recompute portable outcomes, resource accounts and prospective comparisons."""
from collections import Counter
from . import bounds,edges,maps
import json

from . import joint,consumer,study,report,effects,preservation
from .matched import v,require


def industrial():
    tables = {}
    for label in ('vcs-one','bridge-vcs','submission-vcs','pin-vcs','tail-vcs','code-coverage','bit-vcs'):
        rows = v.read(consumer.ROOT/(label+'.json'))
        require(all(r.get('compile_exit',0)==r.get('run_exit',0)==0 for r in rows),
                'Unsuccessful tool')
        tables[label] = dict(jobs=len(rows),results=Counter(r['status'] for r in rows),
                             elapsed=round(sum(r['elapsed'] for r in rows),4),
                             compile=round(sum(r['compile_seconds'] for r in rows),4),
                             simulation=round(sum(r['run_seconds'] for r in rows),4),
                             reporting=round(sum(r.get('report_seconds',0) for r in rows),4))
    for label in ('timing-measured','timing-submissions'):
        path = consumer.ROOT/(label+'.json')
        if not path.exists() and label=='timing-submissions':
            continue
        rows = v.read(path)
        require(all(r['checks']==8 and len(r['logs'])==2 and min(r['pt'],r['dc'])>0
                    for r in rows),'Incomplete constraints check')
        tables[label] = dict(dc_pt_pairs=len(rows),
                             **{k:round(sum(r[k] for r in rows),4) for k in ('elapsed','dc','pt')})
    return tables


def release(names):
    seen = set()
    ids = set()
    combined = []
    summary = {}
    schedule = {}
    for name in names:
        meta = v.read(consumer.ROOT/(name+'.json'))
        first = len(seen)
        items = list(consumer.read(name,seen))
        rows = [r for r,d in items]
        total = study.describe(rows)
        require(len(seen)-first==total['requests']==meta['requests']
                and meta['counts']==report.counts(rows)
                and meta['cost']['tokens']==total['tokens']
                and meta['cache']==total['cache'] and meta['output']==total['output']
                and meta['cohort']==name and len({r['trial'] for r in rows}-ids)==len(rows),
                'Missing or duplicate observations')
        ids.update(r['trial'] for r in rows)
        for r,d in items:
            row,_ = joint.material(name,r,d)
            combined.append(row)
        summary[name] = dict(results=total, elapsed=round(meta['ended']-meta['started'],3),
                             cost=meta['cost'],sha256=meta['sha256'],role=joint.ROLES[name])
        if name in ('workspace','reserve','progress','repeat','missing'):
            schedule[name] = effects.contrast(name,items)
        if name in ('trim','sweep'):
            schedule[name] = (maps.analyze if name=='trim' else maps.observations)(items)
        if name=='prior':
            schedule[name] = edges.analyze(items)
        if name=='brief':
            schedule[name] = effects.indicators(items)
        if name=='timing':
            schedule[name] = bounds.report(items)
        if name=='capacity':
            schedule[name] = study.factorial(rows)
    costs = Counter()
    for rec in summary.values():
        costs.update(rec['cost'])
    totals = study.describe(combined)
    require(len(seen)==totals['requests'] and costs['tokens']==totals['tokens'],'Accounting drift')
    # Raw success is always shown. Held-back items are never positive data candidates.
    return dict(studies=summary, contrasts=schedule, totals=totals, resources=costs,
                cumulative_elapsed=round(sum(x['elapsed'] for x in summary.values()),3),
                industrial=industrial(),
                submitted_null=sum(r['submitted'] and r['reward'] is None for r in combined),
                different_success_files=len({r['source'] for r in combined if r['reward']==1}),
                gaps=[r['trial'] for r in combined if r['public_gap']],
                by_family={k[0]:study.describe(g) for k,g in report.strata(combined,['family']).items()},
                by_activity={k[0]:study.describe(g) for k,g in report.strata(combined,['activity']).items()},
                stability=effects.repeatability(combined),
                changes=preservation.summary([n for n in names if n in ('patterns','cones','progress')]))


if __name__=='__main__':
    import sys
    print(json.dumps(release(sys.argv[1:] or list(joint.ROLES)),indent=2,sort_keys=True))
