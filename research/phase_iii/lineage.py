"""Conservative joint inventory. Never separate previously bound groups.

The input packages are read as data. Only the repository's own consumers run.
This does not prove that two apparently disconnected groups are independent.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from research.phase_ii import consumer
from . import reader
from .reader import digest,require

PRIOR = '0f1de6791185d52989be4677ad03a2f0f28b412f665431e1d88bdafcaf325085'


def references(slot):
    for name in ('origin','parent','paired_start','seed_trial'):
        value = slot.get(name)
        for ref in value if isinstance(value,list) else [value]:
            if isinstance(ref,str):
                yield ref


def records(base,new,pin):
    for task,row in consumer.load(base,PRIOR):
        yield task,row,'prior',task['visible'],set()
    for row,doc in reader.load(new,pin):
        yield row,dict(row,trace=doc['trace'],submission=doc.get('submission')),'current',\
              doc['initial'],set(references(doc['slot']))


def reconcile(samples):
    by_hash = defaultdict(set)
    groups,items,connections = {},{},set()
    for task,row,release,visible,parents in samples:
        name,key = row['trial'],task['keep_together']
        require(name not in items,'Ambiguous trial identity')
        groups.setdefault(key,key)
        items[name] = dict(trial=name,release=release,cohort=row['cohort'],task=task['task'],
                           inherited=key,candidate=row['candidate'],source=row['source'])
        for other in parents:
            connections.add((name,other))
        def add(text,role):
            by_hash[digest(text)].add((name,role,len(text.encode()),task['file']))
        add(visible['spec.md'],'spec')
        add(visible[task['file']],'initial')
        for event in row['trace']:
            if event['executed'] and event['action']['tool']=='edit':
                add(event['action']['content'],'edit')
        if row['submitted']:
            require(digest(row['submission'])==row['source'],'Different submission')
            add(row['submission'],'submission')

    def root(k):
        while groups[k]!=k:
            k = groups[k]
        return k

    def bind(keys):
        names = sorted({root(k) for k in keys})
        for k in names[1:]:
            groups[k] = names[0]

    detached = []
    edges = 0
    for a,b in sorted(connections):
        if b in items:
            edges += 1
            left,right = items[a]['inherited'],items[b]['inherited']
            if left!=right:
                detached.append((a,b))
            bind([left,right])
    collisions = []
    cross = Counter()
    for h,hits in sorted(by_hash.items()):
        keys = {items[t]['inherited'] for t,_,_,_ in hits}
        prior = {role for name,role,_,_ in hits if items[name]['release']=='prior'}
        current = {role for name,role,_,_ in hits if items[name]['release']=='current'}
        for a in prior:
            for b in current:
                cross[a+' to '+b] += 1
        if len(keys)>1:
            bind(keys)
            collisions.append(dict(digest=h,bytes=next(iter(hits))[2],groups=sorted(keys),
                roles=Counter(role for _,role,_,_ in sorted(hits)),
                file_types=sorted({f for _,_,_,f in hits}),sessions=len({t for t,_,_,_ in hits})))
    for row in items.values():
        row['joint'] = root(row['inherited'])
    for hits in by_hash.values():
        require(len({items[t]['joint'] for t,_,_,_ in hits})==1,'File crosses joint groups')
    totals = Counter(r['joint'] for r in items.values())
    result = dict(sessions=len(items),groups_before=len(groups),groups_after=len(totals),
                  largest=totals.most_common(1),linked_trial_pairs=edges,detached=detached,
                  shared_across_releases=cross,collisions=collisions,
                  candidates=Counter(r['joint'] for r in items.values() if r['candidate']))
    return result,items


if __name__=='__main__':
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument('prior',type=Path)
    cmd.add_argument('current',type=Path)
    cmd.add_argument('--sha256',required=True)
    cmd.add_argument('--index',type=Path)
    args = cmd.parse_args()
    result,items = reconcile(records(args.prior,args.current,args.sha256))
    if args.index:
        with args.index.open('x') as f:
            for row in items.values():
                print(json.dumps(row,sort_keys=True),file=f)
    print(json.dumps(result,indent=2,sort_keys=True))
