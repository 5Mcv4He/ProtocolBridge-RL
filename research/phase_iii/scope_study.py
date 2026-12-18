"""Compare availability, actual delivery and preservation at the service boundary."""
from collections import Counter, defaultdict
import json
from . import service_study as study, service_scope as scope
from .exchange import v, require


def signals(data):
    views = Counter()
    for step in data['trace']:
        action = step['action']
        obs = step['observation']
        if action==dict(tool='read',file='scope.json'):
            views['read_requests'] += 1
            views['read_denied'] += int(not step['executed'])
        if obs.get('status')=='FAIL':
            views['failed_checks'] += 1
        if 'scope' in obs or obs.get('file')=='scope.json':
            require(step['executed'],'Unavailable signal')
            views['produced'] += 1
            views['delivered'] += int(step['observation_delivered'])
    return {**{key:views[key] for key in ('read_requests','read_denied','failed_checks',
                                          'produced','delivered')},
            'saw':int(views['delivered']>0),'had_fail':int(views['failed_checks']>0)}


def audit(folder):
    slots = list(scope.allocation())
    for row in study.audit(folder,slots):
        data = v.read(folder/(row['trial']+'.json'))
        yield dict(row,**signals(data),correct=int(row['reward']==1),
                   damaged=None if row['introduced'] is None else int(row['introduced']>0))


def summary(rows):
    totals = study.summary(rows)
    for k in ('read_requests','read_denied','failed_checks','had_fail','produced','delivered',
              'saw','edits','no_change','regression_observed','damaged'):
        totals[k] = sum(r[k] or 0 for r in rows)
    totals['origins'] = {key:sum(r['correct'] for r in rows if r['origin']==key)
                         for key in study.controls.BAD}
    totals['objects'] = {k:sum(r['correct'] for r in rows if r['kind']==k)
                         for k in study.contract.PROFILES}
    return totals


def contrast(rows):
    pairs = defaultdict(dict)
    for r in rows:
        pairs[r['condition']][r['arm']] = r
    require(len(rows)==108 and len(pairs)==36 and
            all(set(g)==set('ARI') for g in pairs.values()),'Not a complete block')
    delta = {}
    for a,b in ('AR','AI','RI'):
        diffs = [(g[a]['kind'],g[b]['correct']-g[a]['correct']) for g in pairs.values()]
        delta[a+b] = dict(up=sum(d>0 for k,d in diffs),down=sum(d<0 for k,d in diffs),
                          without={obj:sum(d for k,d in diffs if k!=obj)
                                   for obj in study.contract.PROFILES})
    return delta


if __name__=='__main__':
    records = list(audit(study.ROOT/'scope-study'))
    print(json.dumps(dict(groups={a:summary([r for r in records if r['arm']==a])
                                  for a in 'ARI'},paired=contrast(records)),indent=2))
