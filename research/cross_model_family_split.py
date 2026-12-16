"""Join historical parent contracts before any adaptive rollouts can be split.

This is a constraint on future splits. No observed outcome or evaluation
receipt is used to choose a side, and no side assignment is made here.
"""
import argparse
from collections import defaultdict
from research import cross_model_restoration as views
from research.cross_model_checkpoint import HOME, dump, read, sha, require

SOURCE = HOME/'history-map.json'
OUTPUT = HOME/'historical-groups.json'


def merge(groups, edges):
    ownership = {}
    for group, members in groups.items():
        require(group in members and members,'Noncanonical original group')
        for member in members:
            require(member not in ownership,'Duplicate historical membership')
            ownership[member] = group
    adjacency = {key:set() for key in groups}
    crossing = {}
    for child, parent in edges.items():
        require(child!=parent and child in ownership and parent in ownership,'Unknown or circular parent')
        a, b = ownership[child], ownership[parent]
        if a!=b:
            crossing[child] = parent
            adjacency[a].add(b)
            adjacency[b].add(a)
    remap, members = {}, defaultdict(list)
    for group in sorted(groups):
        if group in remap:
            continue
        pending = [group]
        while pending:
            key = pending.pop()
            if key in remap:
                continue
            remap[key] = group
            members[group].extend(groups[key])
            pending.extend(adjacency[key])
    require(all(remap[ownership[c]]==remap[ownership[p]] for c,p in edges.items()),'Split parent')
    return dict(previous=len(groups),current=len(members),linked=len(edges),crossing=crossing,
                remap=remap,keep_together={g:sorted(ids) for g,ids in members.items()})


def build():
    derived = read(views.OUTPUT)
    require(views.summarize(derived['rows'])==derived,'Changed derivations')
    edges = {}
    for r in derived['rows']:
        c = r['condition']
        require(edges.setdefault(c['task'],c['base'])==c['base'],'Conflicting parents')
    return dict(schema='paired-derivation-groups-v1',builder=sha(__file__),
                original=sha(SOURCE),derived=sha(views.OUTPUT),
                **merge(read(SOURCE)['keep_together'],edges))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--write',action='store_true')
    args = cli.parse_args()
    result = build()
    if args.write:
        dump(OUTPUT,result)
    require(read(OUTPUT)==result,'Changed split constraints')
    print(result['previous'],result['current'],len(result['crossing']))
