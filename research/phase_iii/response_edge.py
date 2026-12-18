"""Does an APB error sampled outside completion affect AHB retirement?"""
from collections import Counter
from pathlib import Path
import argparse
import json

from research.phase_ii import transfer,mux
from research.phase_ii.challenge import simulate
from .router import once
from .exchange import require,fingerprint

ROUTED = 'ahb_router_v1'
SINGLE = 'finite_ahb_apb_v1'


def modify(source,op):
    """Capture exactly the Setup value, including in the multi-target conversion core."""
    src = once(source,'state_t state;','state_t state; logic setup_error;')
    src = once(src,'SETUP:begin if(!REGISTER_DATA)',
               'SETUP:begin setup_error<=pslverr; if(!REGISTER_DATA)')
    expr = dict(early='setup_error',sticky='(pslverr || setup_error)',
                qualified='(pslverr && setup_error)')[op]
    return once(src,'(pslverr && FAULT!=4)',f'({expr} && FAULT!=4)')


def perturb(mat,routed,mode):
    if mode=='original':
        return mat
    tb,words,n = mat
    bit = {'low':"1'b0",'high':"1'b1",'opposite':'!err' if routed else '!inject'}[mode]
    if routed:
        tb = once(tb,'pslverr[k]=(sel[k]==err);',
                  f'pslverr[k]=sel[k] ? (pready[k] ? err : {bit}) : !err;')
    else:
        tb = once(tb,'pslverr=pready && inject;',f'pslverr=pready ? inject : {bit};')
    return tb,words,n


def jobs():
    bundle = {}
    for row,spec,src in mux.submissions({ROUTED,SINGLE}):
        if row['kind']!='generated':
            continue  # Diagnostic activities share the family but submit stimuli, not RTL.
        route = row['family']==ROUTED
        task = row['task']
        if route:
            c = mux.contract(task,spec)
            def allowed(rtl):
                return mux.policy.source_policy(rtl,c)
        else:
            allowed = transfer.source_policy
        if task not in bundle:
            if route:
                mat = mux.material(c)
                a,b = (mux.materials.reference(c,reg) for reg in (False,True))
            else:
                mat,controls,_ = transfer.assemble(row,spec)
                a,b = controls['reference'],controls['alternate']
            bundle[task] = mat
            for mode in ('original','low','high','opposite'):
                test = perturb(mat,route,mode)
                for name in ('direct','registered','early','sticky','qualified'):
                    rtl = a if name=='direct' else b if name=='registered' else modify(a,name)
                    require(not allowed(rtl),'Invalid control')
                    yield task,route,name,mode,test,rtl,True,None,None
        yield (task,route,row['trial'],'opposite',perturb(bundle[task],route,'opposite'),
               src,False,row['reward'],allowed(src))


def identity(job):
    task,route,name,mode,(tb,words,n),src,control,old,excluded = job
    return dict(task=task,routed=route,name=name,mode=mode,bench=fingerprint(tb),
                vectors=fingerprint(words),inputs=n,source=fingerprint(src),
                control=control,historical=old,excluded=excluded)


def generate(prefix):
    for job in jobs():
        row = identity(job)
        if row['excluded']:
            result = dict(status='skipped')
        else:
            result = simulate(prefix,job[4],job[5])
        yield dict(**row,**result)


def check(rows):
    counts = Counter()
    for job,r in zip(jobs(),rows,strict=True):
        require(identity(job).items()<=r.items(),'Ordering or source drift')
        label = 'multi' if r['routed'] else 'single'
        status = r['status']
        if r['excluded']:
            require(status=='skipped' and not r['control'],'Unknown source')
        elif status=='pass':
            require(r['observations']==r['inputs']>0,'Incomplete run')
        elif status=='counterexample':
            require(0<=r['index']<r['inputs'] and r['expected']!=r['actual'],'Invalid witness')
        else:
            require(status in ('compile_error','simulation_error','simulation_timeout','compile_timeout')
                    and not r['control'],'Nonfunctional control failure')
        if not r['control']:
            counts[f"{label} historical {r['historical']} {status}"] += 1
            continue
        mode,name = r['mode'],r['name']
        passes = name in ('direct','registered')
        if mode=='original':
            passes |= r['routed'] or name=='sticky'
        if mode in ('low','high'):
            passes |= name=={'low':'sticky','high':'qualified'}[mode]
        require(status==('pass' if passes else 'counterexample'),'Coverage changed')
        if not passes:
            missed = name=='qualified' or (name=='early' and mode in ('low','original'))
            if r['routed']:
                expect = ('response','10','01') if missed else ('response','01','10')
            else:
                expect = ('error_start','01','10') if missed else ('response','0','1')
            require((r['check'],r['expected'],r['actual'])==expect,'Unrelated control failure')
        counts[f'{label} {mode} {status}'] += 1
    return counts


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--simulate',action='store_true')
    p.add_argument('--prefix',type=Path)
    args = p.parse_args()
    if args.simulate:
        for z in generate(args.prefix):
            print(json.dumps(z,sort_keys=True),flush=True)
    else:
        path = Path('experiments/phase-iii/response-edge.jsonl')
        print(json.dumps(check([json.loads(s) for s in path.read_text().splitlines()]),indent=2))
