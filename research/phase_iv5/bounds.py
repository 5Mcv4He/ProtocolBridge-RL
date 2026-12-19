"""Which submitted timing inequalities failed? No inference about internal reasoning."""
from collections import Counter,defaultdict
from . import timing,consumer
from .matched import require


def inspect(p,text):
    try:
        data = timing.check.jobs.parse(text.encode())
    except (ValueError,RecursionError):
        return None
    results = timing.check.margins(p,data,'terminal')
    bad = set()
    for port,values in results.items():
        for mode,slack in zip(('hold','setup'),values,strict=True):
            if slack:
                side = 'input' if port in 'ab' else 'output'
                bad.add((side,port,mode,'unsafe' if slack<0 else 'pessimistic'))
    return bad


def report(items=None):
    if items is None:
        items = consumer.read('timing',set())
    summary = defaultdict(Counter)
    causes = defaultdict(Counter)
    targets = {p.name:p for p in timing.design.targets()}
    for r,d in items:
        slot = d['slot']
        p = targets[r['task']]
        key = slot['origin']
        keys = [key,p.name.split('_')[-1],p.name+'/'+key]
        for k in keys:
            summary[k]['records'] += 1
            summary[k]['tokens'] += r['tokens']
            summary[k]['submitted'] += r['submitted']
            summary[k]['repair'] += r['repair']
            summary[k]['untested'] += r['untested']
            summary[k]['success'] += r['reward']==1
            summary[k]['null'] += r['reward'] is None
        if not r['submitted']:
            continue
        defects = inspect(p,d['submission'])
        require((None if defects is None else int(not defects))==r['reward'],'Disputed timing verdict')
        if defects is None:
            continue
        original = inspect(p,d['initial']['constraints.json'])
        lost = ({v[:3] for v in defects}-{v[:3] for v in original}) if original is not None else None
        for k in keys:
            summary[k]['valid'] += 1
            summary[k]['regressed_bound'] += bool(lost)
            for label in {side+'_'+mode for side,port,mode,reason in defects}:
                causes[k][label] += 1
            for meaning in {reason for _,_,_,reason in defects}:
                causes[k][meaning] += 1
    return dict(by_group=dict(summary),overlapping_errors=dict(causes))
