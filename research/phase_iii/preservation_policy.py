"""Select regression repairs using the parent trial only, before re-sampling."""
from collections import Counter
from . import preservation as tasks
from .exchange import require, fingerprint,v

CAP = 300_000
SEATS = 12


def orders():
    bank = tasks.bank()
    info = {}
    for parent,(r,_,text) in bank.items():
        d = v.read(tasks.prior.ROOT/'logic-study'/(parent+'.json'))
        info[parent] = {**r,'tie':fingerprint('preservation/1/'+parent),
                        'prior_tokens':d['audit']['tokens']}
    def shuffled(k):
        return info[k]['tie']
    def breadth(chosen,k):
        return (*(sum(info[x][f]==info[k][f] for x in chosen)
                  for f in ('kind','encoding','origin')),shuffled(k))
    by_kind = []
    while len(by_kind)<len(info):
        by_kind.append(min(set(info)-set(by_kind),key=lambda k:breadth(by_kind,k)))
    return dict(seats=SEATS,cap=CAP,info=info,ranking=dict(
        shuffle=sorted(info,key=shuffled),coverage=by_kind,
        cost=sorted(info,key=lambda k:(info[k]['prior_tokens'],shuffled(k))),
        few_errors=sorted(info,key=lambda k:(info[k]['errors'],shuffled(k))),
        many_new=sorted(info,key=lambda k:(-info[k]['introduced'],shuffled(k)))))


def measure(rows):
    plan = orders()
    index = {(r['arm'],r['parent']):r for r in rows}
    require(len(index)==len(rows)==3*len(plan['info']),'Incomplete grid')
    result = {}
    for arm in tasks.POLICIES:
        result[arm] = {}
        for policy,order in plan['ranking'].items():
            chosen = []
            tokens = 0
            first = None
            for key in order:
                z = index[arm,key]
                if tokens+z['tokens']>CAP:
                    break
                chosen.append(z)
                tokens += z['tokens']
                if len(chosen)==SEATS:
                    first = sum(r['success'] for r in chosen)
            result[arm][policy] = dict(n=len(chosen),tokens=tokens,first_twelve=first,
                success=sum(r['success'] for r in chosen),
                chains=sum(r['repair_opportunity_chain'] for r in chosen),
                collateral=sum(bool(r['introduced_now']) for r in chosen),
                seconds=round(sum(r['seconds'] for r in chosen),2),
                fee_micro_cny=round(sum(r['fee_micro_cny'] for r in chosen)),
                objects=Counter(r['kind'] for r in chosen))
    return result
