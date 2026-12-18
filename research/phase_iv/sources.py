"""Sensitivity audit only. Eligibility always uses the inherited, conservative closure."""
from collections import Counter,defaultdict
from pathlib import Path
import argparse
import json

from research.phase_iii import lineage
from research.phase_iii.reader import require,digest

PIN = '33329234fa4083beaa08417e13ccbedebe5209cd2f5fa32b066545c151991f71'


def components(records,keys):
    parent = {k:k for k in records}
    def root(k):
        while parent[k]!=k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    hits = {}
    for name,row in records.items():
        for n in row['parents']:
            if n in parent:
                parent[root(name)] = root(n)
        for kind in keys:
            for key in row[kind]:
                # Across-role collisions matter. A solution can be a repair start.
                tag = ('artifact' if kind in ('start','edit','delivery') else kind,key)
                parent[root(name)] = root(hits.setdefault(tag,name))
    return {n:root(n) for n in parent}


def audit(base,current):
    samples = list(lineage.records(base,current,PIN))
    seal,original = lineage.reconcile(samples)
    records = {}
    profiles = defaultdict(set)
    for task,row,release,visible,parents in samples:
        k = row['trial']
        obj = task['base'] if release=='prior' else task['object']
        r = dict(parents=parents,task={task['task']},group={task['keep_together']},
                 family=task['family'],object=obj,spec={digest(visible['spec.md'])},
                 start={digest(visible[task['file']])},edit=set(),delivery=set())
        if row['submitted']:
            r['delivery'].add(row['source'])
        for event in row['trace']:
            if event['executed'] and event['action']['tool']=='edit':
                r['edit'].add(digest(event['action']['content']))
        records[k] = r
        if release=='current':
            for key in ('task','family','activity','condition','base_condition','object','feedback','arm','spec','start'):
                profiles[key].add(row[key])
    steps = {}
    for kinds in ((),('task',),('spec',),('start',),('spec','start'),
                  ('spec','start','delivery'),('spec','start','delivery','edit'),
                  ('group',),('spec','start','delivery','edit','group')):
        labels = components(records,kinds)
        counts = Counter(labels.values())
        mix = defaultdict(Counter)
        for k,rec in records.items():
            mix[labels[k]][rec['family']]+=1
        key,n = counts.most_common(1)[0]
        steps['+'.join(('parents',)+kinds)] = dict(components=len(counts),largest=n,
            largest_families=dict(sorted(mix[key].items())),multifamily=sum(len(v)>1 for v in mix.values()))
    old = {k:r['joint'] for k,r in original.items()}
    require(len({(old[k],labels[k]) for k in old})==len(counts)==len(set(old.values())),
            'Sensitivity closure disagrees with frozen conservative rule')
    edges = Counter()
    for item in seal['collisions']:
        edges['tiny' if item['bytes']<=16 else 'longer']+=1
        edges['+'.join(sorted(item['roles']))]+=1
    def join_without(values):
        dropped = {digest(v) for v in values}
        subset = {k:{name:part-dropped if name in ('start','delivery','edit') else part
                     for name,part in r.items()} for k,r in records.items()}
        ids = components(subset,('group','spec','start','delivery','edit'))
        return max(Counter(ids.values()).values())
    ablation = {key:join_without(items) for key,items in
                [('empty',['[]\n']),('short',['[1, 2, 3]']),('both',['[]\n','[1, 2, 3]'])]}
    return dict(records=len(samples),shadow_only=ablation,bridges=seal['collisions'],profiles_iii={k:len(v) for k,v in profiles.items()},
                linked_trial_pairs=seal['linked_trial_pairs'],collision_hashes=len(seal['collisions']),
                collisions_by_size_and_usage=edges,views=steps)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('prior',type=Path)
    cli.add_argument('current',type=Path)
    args = cli.parse_args()
    print(json.dumps(audit(args.prior,args.current),sort_keys=True,indent=2))
