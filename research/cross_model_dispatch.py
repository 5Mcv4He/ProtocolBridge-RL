"""Run paired slots in the frozen order, under one policy and the existing serial controller."""
import argparse
from pathlib import Path

from research.cross_model_v1 import campaign as c
from research.cross_model_v1.episode import read, sha
from research.cross_model_v1.transport import require, MODELS


def next_slot(root, matrix, policy_hash):
    """An incomplete request is never evidence that a provider did not bill it."""
    first = None
    for slot in matrix:
        state = c.inspect_trial(root/slot['trial'],slot,policy_hash)
        require(state != 'review_required','Unsealed attempt. Reconcile before continuing.')
        if first is None and state=='pending':
            first = slot
    return first


def admit_pair(root, policy, slot):
    """Require resources on both sides before the first start. No reservation across services."""
    for provider, limits in policy['providers'].items():
        name = slot['trial'].replace(slot['provider']+'-',provider+'-',1)
        if (root/name).exists():
            continue
        c.endpoint(provider)
        used = c.meter(root,provider)
        require(used['starts']<limits['max_starts'],'No remaining starts for '+provider)
        c.reserve(limits,used,dict(max_tokens=c.LIMITS['output_per_response']))


def dispatch(registry,bundle,root,policy,monitor,count):
    require(type(count) is int and count>0,'Invalid tranche')
    h = sha(policy)
    settings = read(policy)
    entries,matrix = c.inventory(registry)
    require(settings['mode']=='paired' and set(settings['providers'])==set(MODELS)
            and set(settings['enabled'])=={s['task'] for s in matrix}
            and settings['index']==sha(registry/'index.json')
            and Path(settings['root']).resolve()==root.resolve()
            and settings['bindings']==sha(bundle) and sha(policy)==h,'Wrong paired scope')
    capacity = c.resource_check(monitor,settings)
    completed = []
    for _ in range(count):
        require(sha(policy)==h,'Changed policy')
        slot = next_slot(root,matrix,h)
        if slot is None:
            break
        admit_pair(root,settings,slot)

        def check(row):
            # Called under campaign.execute's existing exclusive lock.
            require(sha(policy)==h and row==entries[slot['condition']]
                    and not (root/slot['trial']).exists(),'Another writer advanced the queue')
            historical = row.get('domain')=='x2p' and row.get('kind')=='activity'
            capacity(dict(row,kind='generated') if historical else row)

        c.execute(policy,root,registry,bundle,slot['provider'],check,1)
        require(c.inspect_trial(root/slot['trial'],slot,h)=='sealed','No new sealed trial')
        completed.append(slot['trial'])
    return completed


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('registry','bundle','root','policy','monitor'):
        p.add_argument(key,type=Path)
    p.add_argument('--count',required=True,type=int)
    print(dispatch(**vars(p.parse_args())))
