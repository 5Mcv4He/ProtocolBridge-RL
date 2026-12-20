"""Per-cell pass@k and stratified outcomes. Do not treat retries within one session as draws."""
from collections import Counter, defaultdict
from statistics import mean
from research.phase_iv5.report import counts
from .coverage import require
from .panel import compatible
from .stability import repeats


def compare(rows, key):
    groups = defaultdict(list)
    for r in rows:
        label = r.get(key)
        require(bool(label),'Missing comparison key '+key)
        groups[label].append(r)
    measures = {}
    for k,g in sorted(groups.items()):
        rates = counts(g)
        require(not rates['unknown'],'Unknown outcomes must be quarantined before comparison')
        n = len(g)
        b = rates['success']+rates['failed']
        measures[k] = dict(rates,binary=b,binary_coverage=b/n,conditions=len({r['config'] for r in g}),
                           unsubmitted=n-rates['submitted'],submitted_null=rates['submitted']-b,
                           first_pass=sum(r.get('first')=='PASS' for r in g),
                           first_tested=sum(r.get('first') not in ('NONE',None) for r in g),
                           missing_bounds=[rates['success']/n,(rates['success']+rates['null'])/n])
    raw = [c['raw_rate'] for c in measures.values()]
    binary = [c['binary_rate'] for c in measures.values() if c['binary']]
    return dict(groups=measures,raw_equal=mean(raw),binary_equal=mean(binary) if binary else None,
                binary_groups=len(binary),leave_one_out=None if len(raw)<2 else
                [(sum(raw)-x)/(len(raw)-1) for x in (max(raw),min(raw))])


def report(items,rows):
    target = {i['config']:i for i in items}
    require(target and len(target)==len(items),'Repeated design config')
    require(len({r['trial'] for r in rows})==len(rows) and rows,'Repeated trial or empty session list')
    require({r['config'] for r in rows}==set(target),'Incomplete or out-of-frame observations')
    require(len({(r['model'],r['provider']) for r in rows})==1,'Multiple services')
    bound = []
    for r in rows:
        i = target[r['config']]
        require(compatible(i,r),'Mismatched experiment')
        require(r['submitted'] in (True,False) and (r['reward'] is None or r['submitted']),
                'Cannot attribute outcome')
        bound.append(dict(r,activity=i['activity'],source_family=i['family'],
                          design=i['engineering_object'] or i['base'],ability=i['capability'],
                          enrollment=i['key'],historical_group=i['joint']))
    return dict(totals=counts(bound),repetition=repeats(bound),
                breakdown={key:compare(bound,key) for key in
                           ('enrollment','source_family','design','activity','ability','historical_group')},
                null_reasons=Counter(str(r.get('stop') or r.get('category')) for r in bound if r['reward'] is None))
