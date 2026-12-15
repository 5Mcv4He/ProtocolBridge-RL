"""Reconcile historical exchanges, current activities and freshly checked RTL packages."""
import argparse
import csv
import json
from pathlib import Path
from collections import Counter

from environment.artifact_task.dispatch_v12 import graders
from environment import task_pool_v13
from research.evaluation_inventory import finite, read, sha, inventories, load_training
from scripts import activity_pool_v5, activity_selection_v5
from .transport import MODELS, LIMITS, require, digest, prompt, tools

BASE = Path('experiments/activity-v4')
INVENTORY = BASE/'results/inventory.json'
DOCS = [BASE/'admissions.json', BASE/'strata.json', BASE/'lineage.json',
        BASE/'results/tasks.csv', INVENTORY, Path('experiments/rollout-calibration-v1/results/map.json')]


def prior(manifest):
    """Manifest + line ordinal is an immutable pointer to the full original conditions."""
    records = []
    for file,h in inventories(Path('.'), INVENTORY, manifest):
        for n,r in enumerate(load_training(file,h),1):
            cohort = r.get('cohort') or {}
            v = r.get('versions') or {}
            out = r.get('outcome') or {}
            origin = r.get('task_inputs') or {}
            records.append(dict(manifest=h,line=n,episode=r['episode_id'],task=r['task_id'],
                model=cohort.get('model'),protocol=cohort.get('protocol'),policy=cohort.get('policy'),
                actions=cohort.get('max_actions'),tests=cohort.get('max_tests'),requests=cohort.get('max_requests'),
                reasoning=cohort.get('reasoning'),plan=v.get('plan_sha256'),versions_sha256=digest(v),
                spec=(origin.get('spec') or {}).get('sha256'),
                initial=next((a['sha256'] for k,a in origin.items() if k.startswith('initial') and
                              isinstance(a,dict) and 'sha256' in a),None),
                prompt=digest(r['initial_prompt']) if r.get('initial_prompt') else None,
                reward=out.get('reward'),category=out.get('category'),trajectory=r.get('trajectory_available',True)))
    extra = []
    file = INVENTORY
    while True:
        obj = read(file)
        for field in ('private_manifests','research_only','interrupted_record'):
            if field in obj:
                values = obj[field] if isinstance(obj[field],list) else [obj[field]]
                for value in values:
                    extra.append(dict(inventory=str(file),reason=field,record=value))
        if 'base_inventory' not in obj:
            break
        file = Path(obj['base_inventory'])
    totals = read(INVENTORY)
    require(len(records)==len({r['episode'] for r in records}) and
            len(records)+len(extra)==totals['records'] and
            sum(r['trajectory'] for r in records)==totals['available_tool_trajectories'],'Unreconciled history')
    return records,extra


def visible(root, file, tests=4):
    return dict(file=file,initial=sha(root/'workspace'/file),spec=sha(root/'spec.md'),
                public_tests=tests,public_protocol=digest([prompt(file,20,tests),tools(file),dict(LIMITS,tests=tests)]))


def generated(row):
    receipt = Path(row['admission'])
    require(sha(receipt)==row['admission_sha256'] and row['status'] in ('source_matched_runnable','source_matched_admitted'),'Unqualified RTL')
    package = Path(read(receipt)['package'])
    if not (package/'spec.md').exists():
        package = package/'tasks'/row['task_id']
    public = visible(package,row['deliverable'],2)
    require(public['initial']==row['initial_sha256'],'Initial RTL drift')
    return dict(**public,task_id=row['task_id'],base=row['task_id'],domain=row.get('domain',row['family']),prior_status=row['status'],
                goal=row['task_form'],runtime=row['runner'],start='package',kind='generated',
                gate=row['admission_sha256'],qualification=row.get('consumer_qualification_sha256',read(receipt).get('runtime_qualification_sha256')),
                package=row['package_manifest_sha256'],capabilities=row['capabilities'])


def freeze(checked, manifest):
    records,extra = prior(manifest)
    with DOCS[3].open() as stream:
        bases = {r['task']:dict(family=r['family'],form=r['base_form'],records=int(r['records']))
                 for r in csv.DictReader(stream)}
    require(sum(b['records'] for b in bases.values())==len(records)+len(extra),'Base mapping drift')
    activities = list(activity_pool_v5.catalog())
    selected = {a['task_id'] for a in activity_selection_v5.query(activities,compact=True)}
    receipts = read(DOCS[0])['entries']
    require(set(receipts)=={a['task_id'] for a in activities},'Changed activity inventory')
    entries = []
    for a in activities:
        key = a['task_id']
        require(all(a[k]==receipts[key][k] for k in ('base','gate','file','start','runtime','goal')),
                'Unbound activity')
        entries.append(dict(a,**visible(Path('tasks')/key,a['file']),kind='activity',
                            historical_trials=receipts[key]['trials'],alias=key not in selected))
    entries.extend(generated(r) for r in checked['tasks'])
    for row in finite():
        key = row['task_id']
        graders(key)
        entries.append(dict(**visible(Path('tasks')/key,row['deliverable']),base=key,task_id=key,
             kind='finite',goal=bases[key]['form'],domain=bases[key]['family'],start='original',
             gate=sha(row['quality_evidence']),runtime=row['runtime'],capabilities=row['capabilities'],
             verifier=row['effective_verifier'],revision=row.get('verifier_revision')))
    old = read(DOCS[5])['tasks']
    legacy = [k for k,v in old.items() if v['group']=='historical_x2p']
    for key in legacy:
        bases[key]['full_design']='hold: frozen full-design source, functional controls and native runner required'
    require({e['base'] for e in entries}|set(legacy)==set(bases),'Unknown or omitted base')
    for e in entries:
        e['family']=bases[e['base']]['family']
        e['condition']=digest([e[k] for k in ('task_id','runtime','gate','initial','spec','public_protocol')])
    require(len({r['condition'] for r in entries})==len(entries),'Repeated condition')
    require(len(bases)==93 and len(entries)==154 and len(selected)==71,'Reconcile the new catalog separately')
    return dict(bases=bases,entries=entries,history=records,research_only=extra,
                sources={str(f):sha(f) for f in DOCS},reviews={k:v for k,v in checked.items() if k.endswith('_sha256')})


def schedule(entries, repeats=3):
    """Every first pass precedes repeats. Alternates are experimental arms, never extra bases."""
    ordered = sorted([r for r in entries if not r.get('alias')],key=lambda r:r['condition'])
    for repeat in range(1,repeats+1):
        for i,r in enumerate(ordered):
            order = list(MODELS)
            if (i+repeat)%2==0:
                order.reverse()
            for provider in order:
                yield dict(condition=r['condition'],task=r['task_id'],provider=provider,repeat=repeat,
                           trial=f"{provider}-{r['condition'][:20]}-{repeat:02d}")


def dump(directory, result):
    directory.mkdir(exist_ok=False)
    for name,rows in [('history',result['history']),('entries',result['entries']),
                      ('matrix',list(schedule(result['entries'])))]:
        with (directory/(name+'.jsonl')).open('x') as out:
            for row in rows:
                out.write(json.dumps(row,sort_keys=True,ensure_ascii=False)+'\n')
    index = {k:v for k,v in result.items() if k not in ('history','entries')}
    index.update(models=MODELS,limits=LIMITS,by_kind=Counter(r['kind'] for r in result['entries']),
                 files={f.name:sha(f) for f in sorted(directory.iterdir())})
    (directory/'index.json').write_text(json.dumps(index,indent=2,ensure_ascii=False)+'\n')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('pool_index','profiles','v2_manifest','destination'):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    dump(args.destination,freeze(task_pool_v13.query(args.pool_index,read(args.profiles)),args.v2_manifest))
