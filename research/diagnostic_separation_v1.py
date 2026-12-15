"""Challenge detect versus isolate. Find a collision or prove a bounded address invariant."""
from task_families.diagnostics_v1.objects import controls, predict, LEGAL
from task_families.diagnostics_v1.oracle import score
from task_families.repair_conditions_v2 import require


def challenge(c):
    faults=controls(c)
    if 'base' in c:
        # At a legal single access, two different deviating observations
        # must differ. Thus two equal whole traces can only both be correct.
        visited=0
        require(c['size']<=4096,'Enumeration limit')
        for a in range(c['base'],c['base']+c['size']):
            for size in c['transfer_bytes']:
                if a%size or a+size>c['base']+c['size']:
                    continue
                obs=[predict(c,[[a,size]],k) for k in LEGAL+faults]
                wrong=[v for v in obs[2:] if v!=obs[0]]
                require(len(wrong)==len(set(wrong)), 'Possible overlapping wrong outputs')
                visited+=1
        require(visited>0,'Empty domain')
        return dict(status='same_predicate',legal_single_requests=visited)
    if 'depth' in c:
        # Two controls reject the very same full exchange. Reset prevents
        # that pair from acquiring different error traces later.
        rows=[[1,i+1,0] for i in range(c['depth'])]+[[3,99,1],[4,0,0],[1,1,0],[2,2,3],[0,0,0]]
    else:
        # Change a disabled lane enabled by the reversed strobe, then
        # exercise the other attributes using symmetric strobes.
        rw=next(r for r in c['registers'] if r['access']=='rw')
        mask=rw['write_mask']
        b=next(i for i in range(32) if mask>>i & 1)
        rows=[[rw['address'],1<<(3-b//8),rw['reset']^(1<<b)]]
        rows.extend([r['address'],15,r['reset']^0xffffffff] for r in c['registers'] if r['access']!='w1c')
        rows.extend([r['address'],15,0] for r in c['registers'] if r['access']=='w1c')
    obs=[predict(c,rows,k) for k in LEGAL+faults]
    require(score(c,'detect',rows,obs)['reward']==1 and score(c,'isolate',rows,obs)['reward']==0,
            'No validated collision')
    return dict(status='different_predicates',rows=rows)
