"""Fixed-seat analysis beside the cost-capped stopping rule on fresh repairs."""
from collections import Counter
import json
from . import preservation_study as study
from .preservation_study import policy, require, v


def report(rows):
    design = policy.orders()
    require(len(design['info'])==46 and all(len(order)==len(set(order))==46 and
            set(order)==set(design['info']) for order in design['ranking'].values()),'Rank drift')
    by = {(r['parent'],r['arm']):r for r in rows}
    require(len(by)==len(rows)==138,'Missing or duplicate outcome')
    capped = policy.measure(rows)
    out = {}
    for name,order in design['ranking'].items():
        seats = order[:design['seats']]
        out[name] = {}
        for arm in policy.tasks.POLICIES:
            chosen = [by[k,arm] for k in seats]
            prefix = capped[arm][name]
            count = prefix['n']
            spend = sum(by[k,arm]['tokens'] for k in order[:count])
            require(spend==prefix['tokens']<=design['cap'] and
                    (count==len(order) or spend+by[order[count],arm]['tokens']>design['cap']),
                    'Budget prefix skipped a trial')
            out[name][arm] = dict(seats=len(chosen),passed=sum(r['success'] for r in chosen),
                valid=sum(r['valid'] for r in chosen),objects=len({r['kind'] for r in chosen}),
                tokens=sum(r['tokens'] for r in chosen),
                chains=sum(r['repair_opportunity_chain'] for r in chosen),
                capped=prefix)
    changes = {}
    for a,b in ('AP','PD','AD'):
        contrast = Counter()
        for parent,meta in design['info'].items():
            contrast[meta['kind']] += by[parent,b]['success']-by[parent,a]['success']
        changes[a+b] = {obj:sum(contrast.values())-delta for obj,delta in contrast.items()}
    return dict(rank_digest=v.api.digest(design['ranking']),strategies=out,omit_one=changes)


if __name__=='__main__':
    print(json.dumps(report(list(study.audit(study.ROOT/'keep-study'))),indent=2))
