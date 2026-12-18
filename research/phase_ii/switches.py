"""Cross-tool review. Keep the two APB interconnects and all their controls distinct."""
from collections import Counter
import json
import re
from . import aperture,coverage,mux,screen
from .audit import require
from .report import load


def key(r):
    return (r['task'],r['case'],r['mode'])


def fixed_controls(rows):
    """Select in advance from independent observations, without inspecting VCS results."""
    families={r['trial']:r for r in rows}
    for obs in coverage.read('router-toggle'):
        trial=obs['case']
        if trial not in families or screen.paused(families[trial]):
            yield dict(obs,mode='toggle')
    suspect={r['trial'] for r in aperture.reconcile()['suspect']}
    for obs in coverage.read('router-stable'):
        if obs['case'] in suspect:
            yield dict(obs,mode='stable')
    for obs in coverage.read('router-bubble'):
        yield dict(obs,mode='bubble')


def compare(opened,records):
    expected={key(r):r for r in opened}
    require(len(records)==len(expected)==len(opened),'Incomplete comparison')
    counts=Counter()
    effects=[]
    elapsed=0
    for obs in records:
        k=key(obs)
        require(k in expected,'Unknown or duplicate simulation')
        ref=expected.pop(k)
        require(all(obs[i]==ref[i] for i in ('source','bench','vectors')),'Binding drift')
        for name in ['compile']+(['run'] if not obs['compile_exit'] else []):
            require(obs[name+'_seconds']>0 and re.fullmatch('[0-9a-f]{64}',obs[name+'_sha256']),
                    'Missing evidence')
        if obs['compile_exit']:
            require(obs['status']=='compile_error' and 'run_exit' not in obs,'Compile attribution')
        else:
            require(obs['run_exit']==0 and obs['status'] in ('pass','counterexample'),'No execution')
            if obs['status']=='counterexample':
                require(obs['index']>=0 and obs['expected']!=obs['actual'],'Missing difference')
            else:
                require(obs['observations']>0,'Vacuous observation')
        elapsed+=obs['elapsed']
        counts[obs['mode']+'/'+obs['status']]+=1
        keys=('status','observations','check','index','expected','actual')
        if any(ref.get(i)!=obs.get(i) for i in keys):
            effects.append(dict(key=k,open=ref.get('check',ref['status']),
                                industrial=obs.get('check',obs['status'])))
    return dict(counts=counts,seconds=elapsed,differences=effects)


def report():
    rows=load()[0]
    switches=list(fixed_controls(rows))
    muxes=[dict(r,mode='inverse') for r in coverage.read('mux')]
    runs=coverage.read('router-vcs')
    other=[dict(r,mode='inverse') for r in coverage.read('mux-vcs')]
    results=dict(router=compare(switches,runs),mux=compare(muxes,other))
    # Independently bind all multi-target observations, including VCS-only outcomes.
    expected={(c['task_id'],name):(mux.material(c),src,req) for c,name,src,req in mux.entries()}
    for r in other:
        mat,src,req=expected.pop((r['task'],r['case']))
        coverage.observe(r,r['task'],r['case'],mat,src)
        require(not req or r['status']==req,'Unmet control')
    models={r['trial']:r for r in rows if screen.paused(r)}
    tables={r['task']:aperture.bounds(text) for r,text,_ in aperture.targets()}
    for r in runs:
        n=aperture.material(tables[r['task']],r['mode'])[2]
        if r['status']=='pass':
            require(n==r['observations'],'Incomplete workload')
        elif r['status']=='counterexample':
            require(r['index']<n,'Unknown event')
        if r['case'] not in models:
            require(r['status']==('pass' if r['case'].startswith('reference') else 'counterexample'),
                    'Failed control')
    results['conflicts']=[dict(trial=r['case'],task=r['task'],first=r['check'],index=r['index'])
                          for r in runs if r['mode']=='toggle' and r['case'] in models and
                          r['status']=='counterexample' and models[r['case']]['reward']==1]
    return results


if __name__=='__main__':
    print(json.dumps(report(),indent=2))
