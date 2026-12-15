"""Reconcile the end-of-window measurement map with subsequent industrial qualifications."""
from collections import Counter
from pathlib import Path
import json

from scripts import activity_pool_v5 as pool
from task_families.capsule_repair_v1 import task as bridge, acceptance
from task_families.diagnostics_v3.pool import ROOT, read, sha, require

HOME = bridge.HOME


def recovery():
    result = []
    for shape in read(bridge.full.PLAN)['cohorts']:
        k = shape['task']
        approved = (bridge.SDK/(k+'.json')).is_file()
        record = dict(base=k,suite_size=shape['count'],sdk=approved,unrestricted=False)
        paths = [HOME/'campaigns'/(k+'-'+c+'.json') for c in shape['controls']]
        if all(p.is_file() for p in paths):
            a,b = map(read,paths)
            require(a['task']==b['task']==k and a['suite']==b['suite'] and a['cases']==shape['count']
                    and a['manifest']==b['manifest']==shape['manifest'] and a['archive']!=b['archive']
                    and a['reward']==1 and b['reward']==0,'Unmatched controls')
            record.update(reference_checks=a['checks'],reference_bins=a['bins'],failed_at=b['failed_case'],
                          failure=b['category'],negative_cases=b['cases'],control_seconds=a['seconds']+b['seconds'])
        pins = bridge.pins.DEST/(k+'.json')
        if pins.exists():
            rows = read(pins)
            bridge.pins.verify(read(bridge.PLAN)['objects'][k],rows)
            record.update(pin_jobs=len(rows),checked_edges=sum(r['checked_edges'] for r in rows),
                          pin_seconds=sum(r['compile_seconds']+r['simulation_seconds'] for r in rows))
        if approved:
            meta,_,_,_ = bridge.material(k)
            proof = read(bridge.SDK/(k+'.json'))
            acceptance.validate(k,meta,proof)
            record.update(regression_reward=proof['terminal']['reward'],
                          terminal_control=acceptance.representative(k))
        result.append(record)
    return result


def report():
    covered = HOME/'results/coverage.json'
    prior = read(covered)
    current = list(pool.catalog())
    compact = list(pool.catalog(compact=True))
    by_id = {r['task_id']:r for r in current}
    require(len(by_id)==len(current) and {r['task_id'] for r in compact}<=by_id.keys()
            and prior['by_task'].keys()<=by_id.keys(),'Registry overlap')
    additions = {r['task_id']:r for r in pool.additions()}
    require(by_id.keys()-prior['by_task'].keys()==additions.keys(),'Unexplained change')
    sources = [Path(__file__).resolve(),Path(pool.__file__).resolve(),covered,bridge.full.PLAN,bridge.PLAN,
               bridge.FAMILY,HOME/'lineage.json']
    entries = {}
    for key,row in by_id.items():
        historical = prior['by_task'].get(key)
        if historical:
            require(row['base']==historical['base'] and row['gate']==historical['gate'],'Changed parent')
        entries[key] = dict(base=row['base'],domain=row['domain'],goal=row['goal'],start=row['start'],
                            file=row['file'],runtime=row['runtime'],gate=row['gate'],
                            trials=historical['trials'] if historical else [])
        if row['alternatives']:
            entries[key]['alternatives'] = row['alternatives']
        if key in additions:
            f = ROOT/'tasks'/key/'task.json'
            sources.append(f)
            meta = read(f)
            require(meta['base_task_id']==row['base'] and meta['task_id']==key,'Mismatched derivation')
            entries[key].update(sdk=row['sdk'],origin=row.get('parent_episode'))
    recovered = recovery()
    for r in recovered:
        r['restricted'] = r['base']+'_repair' in additions
    return dict(scope='Four activity studies plus post-inference admission. Each entry is a start, '
                      'not an independent base contract. Compact merges only previously proven aliases. '
                      'SDK challenges do not count as inference. No unrestricted legacy admission.',
                inputs={str(f.relative_to(ROOT)):sha(f) for f in sources},
                active=len(current),compact=len(compact),measured=sum(bool(r['trials']) for r in entries.values()),
                additions=len(additions),by_domain=Counter(r['domain'] for r in current),
                capsules=recovered,entries=entries)


if __name__=='__main__':
    print(json.dumps(report(),indent=2))
