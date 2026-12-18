"""Prospective sampling on accepted languages. Do not read calibration outcomes."""
from . import wave_study as wave
from .service_study import ROOT, audit, generate
from .exchange import fingerprint,require


def orders():
    past = [row for j in range(2) for row in audit(ROOT/f'service{j}',list(generate.allocation(j)))]
    info = {}
    for words,group in wave.catalog.unique():
        c = group[0]
        history = [r for r in past if r['task']==c.c.name]
        require(len(history)==6,'Unknown prior')
        info[c.name] = dict(key=fingerprint('service-language-policy-1/'+c.name),
            prior_tokens=sum(r['tokens'] for r in history),real=sum(n.startswith('service-') for n in c.names),
            failed=sum(r['reward']==0 for r in history),kind=c.c.kind,depth=len(words[0]),
            count=len(words),rate=len(words)/8**len(words[0]))
    def shuffled(name):
        return info[name]['key']
    excluded = []
    def priority(key):
        f = info[key]
        return (sum(info[x]['kind']==f['kind'] for x in excluded),
                sum(info[x]['depth']==f['depth'] for x in excluded),
                sum((info[x]['real']>0)==(f['real']>0) for x in excluded),shuffled(key))
    while len(excluded)<len(info):
        excluded.append(min(set(info)-set(excluded),key=priority))
    return dict(info=info,ranking=dict(
        shuffle=sorted(info,key=shuffled),coverage=excluded,
        cost=sorted(info,key=lambda k:(info[k]['prior_tokens'],shuffled(k))),
        difficulty=sorted(info,key=lambda k:(-info[k]['failed'],-info[k]['real'],shuffled(k))),
        rare=sorted(info,key=lambda k:(info[k]['rate'],shuffled(k)))))


def measure(rows,plan):
    """Common trials for overlapping selections. Account every resource once in global totals."""
    index = {(r['arm'],r['task']):r for r in rows}
    require(len(index)==len(rows)==93,'Missing forms')
    result = {}
    for arm in 'ACW':
        result[arm] = {}
        for name,order in plan['ranking'].items():
            chosen = []
            tokens = 0
            hit = {}
            for key in order[:9]:
                r = index[arm,key]
                tokens += r['tokens']
                chosen.append(r)
                if tokens<=150000:
                    hit = dict(sessions=len(chosen),tokens=tokens,
                               success=sum(x['reward']==1 for x in chosen))
            result[arm][name] = dict(hard_prefix=hit,tokens=tokens,
                seconds=round(sum(x['seconds'] for x in chosen),3),
                grade_seconds=round(sum(x['grade_seconds'] for x in chosen),3),
                success=sum(x['reward']==1 for x in chosen),
                chains=sum(x['repair_opportunity_chain'] for x in chosen),
                coverage=len({x['kind'] for x in chosen}))
    return result
