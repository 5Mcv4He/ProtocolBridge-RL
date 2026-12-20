"""First re-observation of the frozen cohort. Never condition enrollment on a later success."""
from collections import Counter, defaultdict
from statistics import mean
from pathlib import Path
import argparse
import json

from .coverage import read, ROOT, digest, order, require, freeze


def state(row):
    if not row['reviewed']:
        return 'interrupted'
    return {1:'correct',0:'failed',None:'null'}[row['reward']]


def pairs(ledger,original):
    registry = {r['trial']:r for r in ledger}
    require(len(registry)==len(ledger),'Duplicate trial')
    expected = {j['config']:j for j in order(original) if j['wave']==1}
    for cell in original:
        k = cell['config']
        if k not in expected:
            continue
        trial = expected[k]['trial']
        historical = [registry[t] for t in cell['history']]
        valid = [x for x in historical if x['reviewed']]
        require(len(valid)==cell['reviewed'] and 1<=len(valid)<=2,'Original observation missing')
        row = registry.get(trial)
        old = valid[0]
        require(old['config']==k,'Original trial changed')
        if row:
            require(row['phase']=='IV.6' and row['config']==k and
                    all(row[n]==old[n] for n in ('provider','model','task','spec','initial','verifier',
                                                'limits','feedback','joint')),'Unmatched trial')
        yield dict(config=k,trial=trial,prior=cell['history'],task=cell['task'],family=cell['family'],
                   group=old['joint'],origin=old['origin'],historical_starts=len(historical),
                   previous=state(old) if len(valid)==1 else 'two_prior',
                   current=state(row) if row else 'pending',
                   prior_tokens=cell['mean_tokens'],tokens=row['tokens'] if row else None,
                   submitted=row['submitted'] if row else None,
                   unchanged_file=(row['source']==old['source'] if row and row.get('source')
                                   and old.get('source') and len(valid)==1 else None))


def summary(rows):
    singles = [z for z in rows if z['historical_starts']==1]
    observed = [z for z in singles if z['current']!='pending']
    binary = {'correct','failed'}
    scored = [z for z in observed if z['previous'] in binary and z['current'] in binary]
    changed = [z for z in scored if z['previous']!=z['current']]
    same_file = [z for z in observed if z['unchanged_file'] is not None]
    groups = defaultdict(list)
    for z in scored:
        groups[z['group']].append(z['previous']!=z['current'])
    return dict(frame=len(rows),pending=sum(z['current']=='pending' for z in rows),
                singletons=len(singles),observed=len(observed),binary_pairs=len(scored),
                transitions=Counter(z['previous']+'_'+z['current'] for z in observed),
                changed_binary=len(changed),changed_identical_file=sum(z['unchanged_file'] is True for z in changed),
                files_available=len(same_file),same_files=sum(z['unchanged_file'] for z in same_file),
                joint_groups_with_pairs=len(groups),
                group_equal_change_rate=mean(mean(v) for v in groups.values()) if groups else None,
                tokens=sum(z['tokens'] for z in observed),prior_tokens=sum(z['prior_tokens'] for z in observed))


def build(folder,dest):
    ledger = folder/'ledger.jsonl'
    manifest, = read(folder/'manifest.jsonl')
    i = json.loads((ROOT/'intake.json').read_text())
    require(manifest['ledger']==digest(ledger) and manifest['history']==i['history'] and
            digest(ROOT/'original.jsonl')==i['files']['original'],'Cohort drift')
    data = list(pairs(list(read(ledger)),list(read(ROOT/'original.jsonl'))))
    total = summary(data)
    require(total['frame']==1413 and total['singletons']==1271,'Population drift')
    families = {k:summary([r for r in data if r['family']==k]) for k in sorted({r['family'] for r in data})}
    require(sum(g['observed'] for g in families.values())==total['observed'],'Lost strata')
    dest.mkdir()
    seal = freeze(dest/'pairs.jsonl',data)
    freeze(dest/'summary.jsonl',[dict(all=total,families=families,ledger=manifest['ledger'],pairs=seal)])
    return total


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('joint',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    print(json.dumps(build(a.joint,a.out)))
