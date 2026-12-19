"""Primary contrasts based on actual launches, retaining null and service stops."""
from statistics import mean
from collections import Counter
import json
from . import consumer, report
from .matched import require,v

METRICS = ('submitted','untested','success','repair','tokens')


def describe(rows):
    data = report.counts(rows)
    data['stops'] = Counter(r['stop'] for r in rows)
    data['first'] = Counter(r['first'] for r in rows)
    data['tests'] = sum(r.get('attempted',0) for r in rows)
    data['seconds'] = round(sum(r['seconds'] for r in rows),5)
    data['cache'] = sum(r['cache'] for r in rows)
    data['requests'] = sum(r['requests'] for r in rows)
    data['output'] = sum(r['output'] for r in rows)
    data['untested_per_submission'] = data['untested']/data['submitted'] if data['submitted'] else None
    data['tokens_per_delivery'] = data['tokens']/data['success'] if data['success'] else None
    data['tokens_per_repair'] = data['tokens']/data['repair'] if data['repair'] else None
    return data


def difference(rows, column, weights):
    """Complete blocks only. Each contract gets the same weight inside a family."""
    result = {}
    for (family,),panel in report.strata(rows,['family']).items():
        for (task,),group in report.strata(panel,['task']).items():
            levels = report.strata(group,[column])
            require(set(levels)=={(k,) for k in weights} and len({len(g) for g in levels.values()})==1,
                    'Incomplete block')
        cells = report.strata(panel,[column])
        totals = {k:describe(cells[k,]) for k in weights}
        result[family] = {m:sum(w*totals[k][m]/totals[k]['records'] for k,w in weights.items())
                          for m in METRICS}
    summary = {}
    for m in METRICS:
        effects = [r[m] for r in result.values()]
        leave = [(sum(effects)-x)/(len(effects)-1) for x in effects]
        summary[m] = dict(estimate=mean(effects),leave_one_out=[min(leave),max(leave)])
    return dict(by_family=result,equal_weight=summary)


def factorial(rows):
    data = [dict(r,treatment=str(r['limits']['actions'])+'x'+str(r['limits']['tests'])) for r in rows]
    arms = ('10x2','10x4','16x2','16x4')
    groups = report.strata(data,['condition'])
    require(len(groups)==16 and all(Counter(x['treatment'] for x in g)==Counter(arms*2)
            for g in groups.values()),'Missing capacity arm')
    return dict(arms={k[0]:describe(g) for k,g in report.strata(data,['treatment']).items()},
                contrasts={name:difference(data,'treatment',dict(zip(arms,w,strict=True)))
                  for name,w in [('actions',(-.5,-.5,.5,.5)),('tests',(-.5,.5,-.5,.5)),
                                 ('interaction',(1,-1,-1,1))]})


def table(names):
    seen = set()
    entries = {}
    trials = set()
    all_rows = []
    for name in names:
        rows = [r for r,d in consumer.read(name,seen)]
        require(len(rows)==len({r['trial'] for r in rows}) and
                not trials.intersection(r['trial'] for r in rows),'Repeated trial')
        trials.update(r['trial'] for r in rows)
        all_rows.extend(rows)
        entries[name] = dict(total=describe(rows), by_origin={
            k[0]:describe(g) for k,g in report.strata(rows,['activity']).items()})
        if name=='capacity':
            entries[name].update(factorial(rows))
        if name=='matched-r1':
            entries[name]['scaffold_minus_design'] = difference(
                rows,'activity',dict(design=-1,scaffold=1,single=0,compound=0))
    require(len(seen)==sum(r['requests'] for r in all_rows),'Missing receipts')
    return dict(rollup=describe(all_rows),cohorts=entries)


if __name__=='__main__':
    import sys
    print(json.dumps(table(sys.argv[1:]),indent=2))
