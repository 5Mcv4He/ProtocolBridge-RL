"""Resolve post-study activity inputs locally. No model, remote process or workspace creation."""
import argparse
import json
from pathlib import Path

from scripts import activity_pool_v5 as pool
from task_families.diagnostics_v3.pool import ROOT, read, sha, require


def profiles():
    for r in pool.additions():
        yield r
    for key in pool.ending.KEYS:
        sdk,terminal = [d/(key+'.json') for d in (pool.ending.SDK,pool.ending.FULL)]
        if sdk.is_file() and terminal.is_file():
            meta,_ = pool.ending.eligible(key)
            yield dict(base=meta['base_task_id'],start=meta['condition'],runtime=pool.ending.RUNNER,
                       goal=meta['goal'],task_id=meta['task_id'],gate=meta['gate_sha256'])


def qualification(row):
    engine = pool.ENGINES[row['runtime']]
    if engine is pool.task:
        require(pool.identity()==row,'Unqualified identity')
        meta,_,deps,_ = engine.material(row['parent_episode'])
        deps[str(engine.SDK.relative_to(ROOT))] = sha(engine.SDK)
        return meta,deps
    if engine is pool.bridge.task:
        return pool.bridge.eligible(row['base'])
    if engine is pool.swd:
        return engine.eligible()
    if engine is pool.patch:
        return engine.eligible(row['parent_episode'])
    if engine is pool.subset:
        return engine.eligible(row['goal'])
    require(engine is pool.ending,'Unsupported engine')
    key, = [k for k in engine.KEYS if engine.sites.base(k)==row['base']]
    return engine.eligible(key)


def bindings(row, assets):
    """Only namespaced resource paths may be supplied externally, never executable settings."""
    engine = pool.ENGINES[row['runtime']]
    base = row['base']
    meta,deps = qualification(row)
    require((meta['task_id'],meta['gate_sha256'],meta['base_task_id'],meta['condition'],meta['goal'])==
            (row['task_id'],row['gate'],base,row['start'],row['goal']),'Mismatched profile')
    z = dict(runtime=row['runtime'],source_files=deps,feedback='category',config=assets['config'],
             start_condition=row['start'],base_task_id=base,goal=row['goal'],
             trials=[dict(task_id=row['task_id'],trial_id='preflight')])
    if engine is not pool.patch:
        z['selector_file'] = assets['selectors'][base]
    if engine is pool.swd:
        z['capture_root'] = assets['capture_root']
    if engine is pool.bridge.task or engine is pool.ending:
        z['legacy_config'] = assets['legacy_config']
        if engine is pool.ending:
            z['snapshot'] = assets['snapshots'][base]
        else:
            z.update(capsule=assets['capsules'][base],capsule_seeds=assets['capsule_seeds'])
    return z


def challenges(z, start):
    changed = dict(z['source_files'])
    changed[str(start.relative_to(ROOT))] = '0'*64
    foreign = 'selector_file' if 'selector_file' in z else 'config'
    for bad in [dict(z,source_files=changed),dict(z,**{foreign:str(Path(__file__).resolve())})]:
        try:
            pool.resolve(bad)
        except ValueError:
            continue
        raise ValueError('Profile accepted mismatched resources')
    return ['initial_digest',foreign]


def audit(assets, targets=None):
    items = {r['task_id']:r for r in profiles()}
    selected = list(items) if targets is None else targets
    require(selected and set(selected)<=items.keys() and len(selected)==len(set(selected)),
            'Unknown, empty or repeated profile')
    out = []
    for name in selected:
        row = items[name]
        z = bindings(row,assets)
        require(pool.resolve(z)=='preflight','Resolver mismatch')
        files = z['source_files']
        require(all(not Path(k).is_absolute() and '..' not in Path(k).parts for k in files),
                'Private path in receipt')
        root = ROOT/'tasks'/name
        start = root/'workspace'/read(root/'task.json')['deliverable']
        for f in (root/'task.json',root/'spec.md',start):
            require(files[str(f.relative_to(ROOT))]==sha(f),'Unsealed material')
        out.append(dict(task_id=name,base=row['base'],condition=row['start'],runtime=row['runtime'],
                        gate=row['gate'],rejected=challenges(z,start),dependencies=len(files),initial=sha(start),spec=sha(root/'spec.md')))
    return dict(checker=sha(__file__),pool=sha(pool.__file__),profiles=out,
                scope='Local binding only. Does not check remote availability or authorize execution.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('resources',type=Path,help='Trusted operator path map. Never publish this input.')
    parser.add_argument('--task',action='append')
    args = parser.parse_args()
    print(json.dumps(audit(read(args.resources),args.task),indent=2))
