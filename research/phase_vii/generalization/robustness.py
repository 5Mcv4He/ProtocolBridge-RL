"""Paired absolute changes with sensitivity to leaving one engineering family out.

Family is the generating code unit, not a guaranteed independent lineage.
Average seeds and starts within each design before any sign changes.
"""
from collections import defaultdict
from itertools import product
from statistics import mean
from research.phase_vi.assets import require


def contrast(rows,families,n):
    grouped=defaultdict(list)
    changes={}
    for obj,f in families.items():
        delta=[]
        for a,b in rows:
            for r in [a,b]:
                require(set(r['by_object'])==set(families) and
                        sum(r['by_object'].values())==r['success'] and r['n']==n*len(families),
                        'Unpaired designs')
            delta.append((b['by_object'][obj]-a['by_object'][obj])/n)
        changes[obj]=mean(delta)
        grouped[f].append(changes[obj])
    by={k:mean(x) for k,x in grouped.items()}
    values=list(by.values())
    report=dict(designs=changes,by_family=by,design_mean=mean(changes.values()),
                family_mean=mean(values),families=len(values),comparisons_within_object=len(rows)*n)
    if len(values)>1:
        null=[sum(x*s for x,s in zip(values,signs)) for signs in product([-1,1],repeat=len(values))]
        report.update(leave_one=[mean(values[:j]+values[j+1:]) for j in range(len(values))],
              sign_tail=sum(abs(v)>=abs(sum(values))-1e-10 for v in null)/len(null))
    return report


def analyze(summary):
    from . import systems,replication,priority
    reports={}
    maps=[{c.family:group for group,c,_,_ in gen()} for gen in (systems.targets,replication.systems)]
    priority_map={c.name:'arbitration' for c in priority.CIRCUITS}
    def compare(key,src,arms,conditions,groups,n=4):
        data=summary[src]['models']
        by=data.get('by_run',data)
        rows=[]
        for left,right in arms:
            for c,d in conditions:
                for seed in (712,942):
                    rows.append((by[f'{src}-{seed}-{left}'][c],by[f'{src}-{seed}-{right}'][d]))
        reports[key]=contrast(rows,groups,n)
    compare('local_order','prio',[('ordered','priority')],[('module','module')],priority_map)
    compare('whole_order','whole',[('ordered','priority')],[('mechanism','mechanism')],priority_map)
    for src,baseline,trained,assisted,group in [
            ('rtl','last','mixed','note',maps[0]),('twin','constant','joint','guided',maps[0]),
            ('other','constant','joint','guided',maps[1])]:
        if src not in summary:
            continue
        both=[(a,a) for a in (baseline,trained)]
        for mode in ['system',assisted]:
            compare(src+'/'+mode,src,[(baseline,trained)],[(mode,mode)],group)
        compare(src+'/guidance',src,both,[('system',assisted)],group)
        if src=='other':
            compare(src+'/placement',src,both,[('distant',assisted)],group)
    keys=sorted((v['sign_tail'],k) for k,v in reports.items() if 'sign_tail' in v)
    high=0.
    for i,(p,k) in enumerate(keys):
        high=max(high,min(1.,(len(keys)-i)*p))
        reports[k]['holm']=high
    return reports


if __name__=='__main__':
    from .holdout import REPORT
    from research.phase_vi.pipeline import read
    import json
    print(json.dumps(analyze(read(REPORT/'summary.json')),sort_keys=True,indent=2))
