"""Add per-role work counts to a sealed prefix. Omit reserved verdicts and scenario identities."""
import argparse
import math
from collections import Counter
from pathlib import Path

from research.cross_model_checkpoint import HOME, dump, grade_cost, verify
from research.cross_model_v1 import exchange
from research.cross_model_v1.episode import read, sha
from research.cross_model_v1.transport import require,digest

ROOT=HOME/'paired-study'


def measure(result,folder):
    if 'controls' in result and 'control_bank_sha256' in result:
        totals=Counter()
        for control in result['controls']:
            path=folder/control['control']/'result.json'
            require(path.resolve().parent.parent==folder.resolve() and sha(path)==control['result_sha256'],
                    'Invalid control receipt')
            child=read(path)
            require(child.get('compile_exit')==control['compile_exit'],'Control compile mismatch')
            totals.update(measure(child,path.parent))
        return dict(totals)
    tools=grade_cost(result)
    if 'cases' in result:
        # A reused or unavailable build has no compile exit. Each executed case
        # contributes once, regardless of whether it reached a functional verdict.
        require(not tools['simulation'],'Ambiguous simulation counters')
        if result.get('compile_exit') is None:
            tools['compile']=[]
        tools['simulation']=[None for case in result['cases'] if type(case.get('simulation_exit')) is int]
    out={}
    for key,times in tools.items():
        out[key]=len(times)
        out[key+'_timed']=sum(x is not None for x in times)
        out[key+'_measured_seconds']=sum(x for x in times if x is not None)
    return out


def export(home,n):
    main=verify(ROOT,n)
    adaptive=read(ROOT/'derived/inventory.json')
    records=[]
    for group,items in [('primary',main['results'].values()),('read-phase',adaptive['results'])]:
        for item in items:
            trial=item['trial']
            root=home/group/trial
            public=ROOT if group=='primary' else ROOT/'derived'
            files=exchange.evidence_files(root)
            if (root/'completion.json').exists():
                projected=public/'training'/(trial+'.json')
                require(sha(projected)==sha(root/'projection.json') or read(projected)==read(root/'projection.json'),
                        'Projection drift')
                obj=read(projected)
                require(read(root/'completion.json')['evidence_files']==files and
                        files['projection.json']==sha(root/'projection.json') and
                        (group!='primary' or read(public/'accounting'/(trial+'.json'))['seal']==sha(root/'completion.json')),
                        'Unsealed resources')
            else:
                obj=read(public/'interruptions'/(trial+'.json'))
                require(obj.get('receipt',obj.get('evidence'))==digest(files),'Interruption drift')
            rows={}
            for timer in sorted(root.glob('*-timing.json')):
                name=timer.name.removesuffix('-timing.json')
                role='public' if name.startswith('public-') else 'heldout' if name=='reserved' else name
                folder=root/name if role=='heldout' else root/'session'/name
                path=folder/'result.json' if role=='public' else root/(name+'.json')
                value=read(path)
                sec=read(timer)['seconds']
                require(read(timer)['role']==role and type(sec) in (float,int) and math.isfinite(sec)
                        and sec>=0 and files[str(path.relative_to(root))]==sha(path)
                        and files[timer.name]==sha(timer),'Bad role or time')
                rows[name]=dict(grade_seconds=sec,source=sha(path),timer=sha(timer),**measure(value,folder))
            records.append(dict(trial=trial,branch=item.get('branch','primary'),provider=item['provider'],
                                grades=rows))
    return dict(schema='role-work-v1',prefix=sha(ROOT/f'inventory-{n:04d}.json'),
                derived=sha(ROOT/'derived/inventory.json'),rows=records)


def analyze(data,n):
    idx=read(ROOT/f'lineage-{n:04d}.json')
    require(data['prefix']==idx['primary_checkpoint'] and data['derived']==idx['adaptive_checkpoint']
            and len(data['rows'])==len(idx['rows']),'Mismatched population')
    totals={}
    for item,line in zip(data['rows'],idx['rows']):
        require(all(item[k]==line[k] for k in ('branch','trial','provider')),'Wrong trial')
        group=totals.setdefault(line['branch'],Counter())
        for role,r in item['grades'].items():
            require(role in ('terminal','reserved') or role.startswith('public-'),'Foreign role')
            for key in ('compile','simulation'):
                require(0<=r[key+'_timed']<=r[key] and r[key+'_measured_seconds']>=0 and
                        (r[key+'_timed'] or r[key+'_measured_seconds']==0),'Timing mismatch')
                group.update({key:r[key],key+'_timed':r[key+'_timed']})
                if r[key+'_timed']:
                    group.update({key+'_measured_seconds':r[key+'_measured_seconds']})
            require(math.isfinite(r['grade_seconds']) and r['grade_seconds']>=0,'Invalid timer')
            group.update(grade_seconds=r['grade_seconds'],reports=1)
    return dict(totals)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('n',type=int)
    p.add_argument('--export-from',type=Path)
    args=p.parse_args()
    out=ROOT/f'work-{args.n:04d}.json'
    if args.export_from:
        data=export(args.export_from,args.n)
        dump(out,dict(data,summary=analyze(data,args.n)))
    data=read(out)
    require(analyze(data,args.n)==data['summary'],'Changed work summary')
    print(data['summary'])
