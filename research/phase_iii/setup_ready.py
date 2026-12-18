"""Challenge dependence on APB Setup readiness without changing Access outcomes."""
import argparse
from collections import Counter
from pathlib import Path
from itertools import product
import json

from . import response_edge as edge
from .exchange import require
from .receiver import ROOT

FAULTS = ('skip','read','error')
GOOD = ('direct','registered')


def drive(test,route,level):
    require(level in (0,1),'Not a binary readiness')
    tb,words,n = edge.perturb(test,route,'opposite')
    if level:
        tb = change(tb,route)
    return tb,words,n


def change(tb,route):
    if route:
        mark = 'prdata[k]=(sel[k] && pready[k]) ? payload : ~payload;'
        tail = 'if(!setup_seen && sel[k]) pready[k]=1;'
    else:
        mark = 'prdata=pready?payload:~payload;'
        tail = 'if(phase==0) pready=1;'
    # Compute early response pins independently of this changed readiness.
    tb = edge.once(tb,mark,mark+' '+tail)
    return tb


def inject(src,fault,trigger):
    require(fault in FAULTS and trigger in (0,1),'Unknown fault')
    src = edge.once(src,'state_t state;',
        'state_t state; logic setup_hit,setup_fault; logic[31:0] setup_read;')
    start = 'SETUP:begin if(!REGISTER_DATA)data_q<=hwdata;state<=ACCESS;end'
    cond = 'pready' if trigger else '!pready'
    path = f'if({cond}) state<=DONE;else state<=ACCESS;' if fault=='skip' else 'state<=ACCESS;'
    src = edge.once(src,start,
        f'SETUP:begin setup_hit<={cond};setup_fault<=pslverr;setup_read<=prdata;'
        f'if(!REGISTER_DATA)data_q<=hwdata;{path}end')
    if fault=='read':
        return edge.once(src,'read_q<=prdata;','read_q<=setup_hit ? setup_read : prdata;')
    if fault=='error':
        return edge.once(src,'(pslverr && FAULT!=4)','((setup_hit ? setup_fault : pslverr) && FAULT!=4)')
    return src


def jobs():
    for task,routed,name,mode,mat,src,control,old,skip in edge.jobs():
        if not control:
            if old==1:
                tb,words,n = mat
                for level in range(2):
                    test = (change(tb,routed) if level else tb,words,n)
                    yield task,routed,name,level,test,src,False,old,skip
            continue
        if mode!='original' or name not in GOOD:
            continue
        for level in range(2):
            test = drive(mat,routed,level)
            yield (task,routed,name,level,test,src,True,None,None)
            if name=='direct':
                for fault,trigger in product(FAULTS,range(2)):
                    yield (task,routed,f'{fault}_{trigger}',level,test,inject(src,fault,trigger),
                           True,None,None)


def generate(prefix):
    for job in jobs():
        syntax = job[-1]
        yield dict(**edge.identity(job),**(dict(status='skipped') if syntax else
                                          edge.simulate(prefix,job[4],job[5])))


def maps():
    routes = {}
    for r,s,_ in edge.mux.submissions({edge.ROUTED}):
        if r['kind']=='generated':
            routes[r['task']] = edge.mux.contract(r['task'],s)
    require(len(routes)==2,'Changed routing maps')
    return routes


def isolated(rows):
    contracts = maps()
    for (task,route,name,level,mat,src,control,old,skip),r in zip(jobs(),rows,strict=True):
        if not route or not control:
            continue
        c = contracts[task]
        vectors = list(edge.mux.patterns(c))
        n = len(c['windows'])
        body = Path(edge.mux.__file__).with_suffix('.sv').read_text().replace('TARGET_COUNT',str(n))
        def sample(parts):
            return drive(edge.mux.bench(parts,(32,3,1,n,32,4,32,3,1),body),route,level)
        require(mat==sample(vectors),'Different original schedule')
        yield task,route,name,level,sample([w for w in vectors if w[3]]),src,True,None,None
        if level==0 and name in ('direct','skip_1'):
            z = next(q for q in rows if q['task']==task and q['mode']==0 and q['name']=='skip_1')
            case = vectors[z['index']]
            require(case[3]==0 and case[-1]==1,'Unexpected selected target')
            yield task,route,name,'hole',sample([case]),src,True,None,None


def classify(job,r,subset):
    require(edge.identity(job).items()<=r.items(),'Input identity drift')
    if r['status']=='pass':
        require(r['observations']==r['inputs']>0,'Incomplete activity')
    elif r['status']=='counterexample':
        require(0<=r['index']<r['inputs'] and r['expected']!=r['actual'],'Missing discrepancy')
    else:
        require(not r['control'] and r['status'] in ('compile_error','simulation_timeout',
                'compile_timeout','simulation_error','skipped'),'Inconclusive control')
    if not r['control']:
        return 'history_'+r['status']
    name,route,level = r['name'],r['routed'],r['mode']
    if name in GOOD:
        require(r['status']=='pass','Rejected legal bridge')
        return 'legal'
    fault,trigger = name.split('_')
    # The router's internal default responder is ready even for a missing destination.
    hole = route and name=='skip_1' and (level=='hole' or (level==0 and not subset))
    if not hole and int(trigger)!=level:
        require(r['status']=='pass','Unrelated effect')
        return 'inactive'
    require(r['status']=='counterexample','Missed active defect')
    mark = (r['check'],r['expected'],r['actual'])
    if hole:
        require(mark==('response','10','01'),'Not default-response contamination')
        return 'hole'
    if fault=='read':
        require(r['check']==('read' if route else 'readback') and
                int(r['expected'],16)^int(r['actual'],16)==0xffffffff,'Unrelated read mismatch')
    elif fault=='skip':
        require(mark==(('early','0','01') if route else ('access','11','00')),'Not premature')
    else:
        require(fault=='error' and mark==(('response','01','10') if route else ('response','0','1')),
                'Unrelated status mismatch')
    return fault


def review(rows,subsets):
    require(len(rows)==400 and len(subsets)==36,'Missing experiment')
    output = {}
    for label,inputs,records in [('all',jobs(),rows),('isolated',isolated(rows),subsets)]:
        groups = {}
        for j,r in zip(inputs,records,strict=True):
            effect = classify(j,r,label=='isolated')
            groups.setdefault(str(r['mode']),Counter())[effect] += 1
        output[label] = groups
    return output


def run(prefix):
    a = list(generate(prefix))
    b = [dict(**edge.identity(j),**edge.simulate(prefix,j[4],j[5])) for j in isolated(a)]
    return a,b


if __name__=='__main__':
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument('--simulate',action='store_true')
    cmd.add_argument('--prefix',type=Path)
    args = cmd.parse_args()
    data = run(args.prefix) if args.simulate else [
        [json.loads(s) for s in (ROOT/(file+'.jsonl')).read_text().splitlines()]
        for file in ('setup-ready','setup-isolated')]
    print(json.dumps(review(*data),indent=2))
