"""Reconcile the final paired wave with the earlier checkpoint, without using held-out labels."""
import argparse
from collections import Counter

from research import cross_model_checkpoint as ck
from research.cross_model_sensitivity import bounds
from research.cross_model_three_sweeps import REVIEW
from research.cross_model_v1.transport import MODELS,require


def reconcile(matrix, earlier, final, excluded):
    ids = [s['trial'] for s in matrix]
    start = len(earlier)
    require(len(set(ids))==len(ids) and set(ids)==set(final) and set(ids[:start])==set(earlier)
            and all(final[t]==row for t,row in earlier.items()),'Changed prefix or missing position')
    tail = ids[start:]
    require(tail and excluded in earlier,'Missing comparison boundary')
    # The budget incident affected one pair. Use equal support across all three
    # waves by excluding its entire condition from this sensitivity analysis.
    held = earlier[excluded]['condition']
    sample = [s for s in matrix if s['condition']!=held]
    require(not any(final[t]['condition']==held for t in tail),'Review overlaps remainder')
    by_provider = {k:Counter() for k in MODELS}
    for t in tail:
        row = final[t]
        k = row['provider']
        require(row['trial']==t and row['reviewed'] and row['server_models']==[MODELS[k]]
                and row['requests']>0 and row['tests']>0 and row['reported_tokens']>0
                and (row['submitted'] or row['reward'] is None),'Unaudited remainder')
        by_provider[k].update(starts=1,requests=row['requests'],public_tests=row['tests'],
                              submitted=int(row['submitted']),repairs=int(row['verified_repair']),
                              tokens=row['reported_tokens'],micro_cny=row['cost']['undiscounted_micro_cny'])
        by_provider[k][{1:'pass',0:'fail',None:'null'}[row['reward']]] += 1
    return dict(trials=tail,providers=by_provider,excluded_condition=held,
                sensitivity=bounds(sample,{s['trial']:final[s['trial']] for s in sample}))


def report(root):
    before,after = (root/f'inventory-{n:04d}.json' for n in (844,888))
    old = ck.read(before)['results']
    new = ck.verify(root,888)['results']
    entries,matrix = ck.campaign.inventory(ck.HOME/'registry')
    slots = [dict(s,base=entries[s['condition']]['base'],family=entries[s['condition']]['family'])
             for s in matrix]
    require(len(old)==844 and len(new)==888 and slots[842]['trial']==REVIEW,'Wrong checkpoint')
    return dict(before=ck.sha(before),after=ck.sha(after),**reconcile(slots,old,new,REVIEW))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--write',action='store_true')
    args = cli.parse_args()
    root = ck.HOME/'paired-study'
    path = root/'closure-0888.json'
    data = report(root)
    if args.write:
        ck.dump(path,data)
    require(ck.read(path)==data,'Closure changed')
    print(data['providers'],data['sensitivity']['all_bases'])
