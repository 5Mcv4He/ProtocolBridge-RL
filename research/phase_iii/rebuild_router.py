"""Reconstruct the five historical public packages and replay the pin amendment."""
import argparse
from pathlib import Path
from time import monotonic

from task_families import router_core
from task_families.router_v2 import generate as page
from task_families.router_v3 import materialize, upgrade as driver
from task_families.router_v4 import contract, execution
from task_families.router_v5 import upgrade as page_owner
from task_families.router_v6 import upgrade as word_owner
from . import routing_gate as gate
from .routing_gate import router,require,v,fingerprint


def recipes():
    plans = router.plans()
    seen = set()
    for n in (1,2):
        path = Path(f'experiments/task-space-v1/production/round{n}-generation-plan.json')
        for c in v.read(path)['contracts']:
            task = c['task_id']
            if task not in plans:
                continue
            require(task not in seen and plans[task]['table']==[(a,a+w-1) for a,w in c['windows']],
                    'Conflicting contract')
            seen.add(task)
            yield n,c,plans[task]
    require(seen==set(plans),'Missing generation source')


def build(dest,n,c):
    dest.mkdir()
    base = dest/'source'
    run = dest/'execution'
    target = dest/'package'
    if n==1:
        page.generate(c,base)
        materialize.materialize(base,run)
        driver.upgrade(run,dest/'qualified')
        page_owner.upgrade(dest/'qualified',target)
    elif n==2:
        router_core.generate(c,base,contract)
        execution.materialize(base,run)
        word_owner.upgrade(run,target)
    else:
        raise ValueError('Unknown generation route')
    return target


def checked(root,task,plan):
    # Never execute code from the output tree without the pinned manifest.
    require(v.sha(root/'family-manifest.json')==plan['package'],'Historical package mismatch')
    text,table = router.contract(root)
    require(table==plan['table'] and fingerprint(text+router.NOTE)==plan['revised']
            and (root/'tasks'/task/'spec.md').is_file(),'Contract mismatch')
    return root


def cases(root,task,plan,history):
    checked(root,task,plan)
    fixtures = {f.stem:f.read_text() for f in (root/'fixtures/task002').glob('*.sv')}
    schedules = router.challenges(plan['table'])
    for mode,digest in gate.ANCHORS.items():
        _,rows = gate._review(mode,digest)
        sources = dict(fixtures)
        if mode=='cancel_w':
            sources = {key:fixtures[key] for key in router.half_reset.LEGAL}
            sources.update({key:src for key,src,_ in router.mutants(fixtures['reference'])})
        sources.update({key:history[key] for key in plan['history']})
        require(sources.keys()==router.expected_cases(plan,mode),'Incomplete bank')
        for r in rows:
            if r['task']==task:
                src = sources[r['case']]
                router.aperture.check(src)
                require(fingerprint(src)==r['source'],'Unbound source')
                yield r,src,schedules[mode]


def originals():
    ids = {key for _,_,p in recipes() for key in p['history']}
    refs = {r['trial']:src for r,_,src in router.aperture.targets() if r['trial'] in ids}
    require(refs.keys()==ids,'Missing historical case')
    return refs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dest',type=Path)
    parser.add_argument('--simulate',action='store_true')
    parser.add_argument('--prefix',type=Path)
    parser.add_argument('--reuse',action='store_true')
    args = parser.parse_args()
    if not args.reuse:
        args.dest.mkdir()
    history = originals()
    for n,c,p in recipes():
        key = c['task_id']
        d = args.dest/key
        start = monotonic()
        root = d/'package' if args.reuse else build(d,n,c)
        checked(root,key,p)
        print(key,p['package'],round(monotonic()-start,3),flush=True)
        count = 0
        for r,src,test in cases(root,key,p,history):
            if args.simulate:
                obs = gate.challenge.simulate(args.prefix,test,src)
                require(r['icarus']=={k:x for k,x in obs.items() if k not in ('compile_s','simulation_s')},
                        'Different first observation')
            count += 1
        print('simulated' if args.simulate else 'bound',count,flush=True)


if __name__=='__main__':
    main()
