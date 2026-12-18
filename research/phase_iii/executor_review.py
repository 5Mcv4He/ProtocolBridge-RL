"""Require an ordered public action/feedback receipt for every SDK dispatch."""
from collections import Counter
import json
from math import isfinite

from . import executor_study as es
from .exchange import v,require

ROOT = es.ROOT


def measure(doc,meter):
    es.checked(doc,meter)
    rows = meter['dispatches']
    require(all(isfinite(n) and n>=0 for n in [meter['setup'],*(r['transport'] for r in rows)]),
            'Invalid duration')
    return dict(dispatches=len(rows),setup=meter['setup'],transport=sum(r['transport'] for r in rows))


def offline(records):
    starts = list(es.baseline())
    require(len(records)==len(starts)==12,'Missing replay')
    total = Counter()
    for s,r in zip(starts,records,strict=True):
        d = v.read(ROOT/'keep-study'/(s['trial']+'.json'))
        a = es.study.observe(d)
        require(d['slot']==s and r['trial']==s['trial'] and r['trace']==v.api.digest(d['trace'])
                and a['source']==r['source'] and a['reward']==r['reward'],'Unbound replay')
        total.update(measure(d,r['meter']))
    return dict(total)


def audit(path):
    meters = v.read(path.parent/'executor-meters.json')
    slots = list(es.allocation())
    require(len(slots)==len(meters)==24 and set(meters)=={s['trial'] for s in slots}
            =={p.stem for p in path.glob('*.json')},'Missing session')
    seen = set()
    for s in slots:
        d = v.read(path/(s['trial']+'.json'))
        require(d['slot']==s,'Different experiment')
        for c in d['calls']:
            key = c['response']['id']
            require(key not in seen,'Reused response')
            seen.add(key)
        yield dict(es.study.observe(d),**measure(d,meters[s['trial']]))


def compare(rows):
    report = {}
    pairs = []
    for key in ('direct','sdk'):
        g = [r for r in rows if r['executor']==key]
        index = {r['paired_start']:r for r in g}
        require(len(g)==len(index)==12,'Incomplete arm')
        pairs.append(index)
        report[key] = {k:round(sum(r[k] for r in g),5) for k in (
            'dispatches','setup','transport','actions','submitted','submitted_untested',
            'success','repair_opportunity_chain','requests','tokens','seconds','grade_seconds')}
    outcomes = Counter()
    for s in es.baseline():
        a,b = (group[s['trial']] for group in pairs)
        require(all(a[k]==s[k]==b[k] for k in s if k!='trial'),'Unpaired treatments')
        outcomes[str(a['reward'])+' / '+str(b['reward'])] += 1
    return dict(report,paired=outcomes)


if __name__=='__main__':
    print(offline([json.loads(s) for s in (ROOT/'sdk-replay.jsonl').read_text().splitlines()]))
    if (ROOT/'executor-study').exists():
        print(json.dumps(compare(list(audit(ROOT/'executor-study'))),indent=2))
