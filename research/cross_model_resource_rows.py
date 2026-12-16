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


def capsule_work(result,folder,role):
    """The parent and sealed timer carry the role. Pins identify the bench instead."""
    pins=result['handoff']
    job=folder/'pins'
    identity=read(job/'evidence/request.json')['identity']
    require(role in ('public','terminal','heldout') and result['evaluation_role']==role
            and identity=={k:pins[k] for k in ('manifest','source','bench','plan')}
            and pins['source']==result['source_sha256']==sha(job/'evidence/candidate.sv')
            and pins['archive']==sha(job/'evidence.tgz')
            and pins['compile_exit']==pins['simulation_exit']==0
            and ('campaign' in result)==(role=='terminal' and pins['reward']==1)
            and (folder/'suite').exists()==('campaign' in result), 'Unmatched capsule pins')
    totals=Counter(measure(pins,job))
    if 'campaign' in result:
        full=result['campaign']
        suite=folder/'suite'
        request=read(suite/'evidence/request.json')
        binding=request['identity']
        grade=suite/'evidence/grade'
        evidence=read(grade/'result.json')
        require(request['module']=='scripts.capsule_job_v4' and binding['role']=='capsule'
                and binding['control']=='submission' and binding['pin_plan']==pins['plan']
                and binding['manifest']==pins['manifest'] and full['archive']==sha(suite/'evidence.tgz')
                and binding['source']==full['source']==evidence['source_sha256']==pins['source']
                and full['suite']==sha(grade/'cases.json')==evidence['suite_sha256']
                and evidence['compile_exit']==0 and not evidence.get('compile_reused')
                and len(evidence['cases'])==full['cases']>0
                and all(case['simulation_exit']==0 for case in evidence['cases']),
                'Unmatched capsule campaign')
        totals.update(compile=1,simulation=full['cases'])
    require(totals['compile']==result['compile_calls'] and totals['simulation']==result['simulation_calls'],
            'Unmatched capsule work')
    return dict(totals)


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
    if result.get('schema')=='bridge-site-v1' and 'handoff' in result:
        # One short pin job can trigger a separate full campaign. Its timers
        # include transfers and must not be attributed to any one subprocess.
        pins=result['handoff']
        require(pins['source']==result['source_sha256'] and pins['role']==result['evaluation_role']
                and pins['compile_exit']==pins['simulation_exit']==0,'Different pin job')
        totals=Counter(measure(pins,folder/'pins'))
        if 'campaign' in result:
            full=result['campaign']
            work=folder/'grade'
            evidence=read(work/'result.json')
            require(sha(work/'result.json')==full['result'] and full['source']==evidence['source_sha256']==pins['source']
                    and full['suite']==sha(work/'cases.json') and len(evidence['cases'])==full['cases']
                    and evidence['compile_exit']==0 and not evidence.get('compile_reused')
                    and all(row['simulation_exit']==0 for row in evidence['cases']),'Changed full campaign')
            totals.update(compile=1,simulation=len(evidence['cases']))
        require(totals['compile']==result['compile_calls'] and totals['simulation']==result['simulation_calls'],
                'Unmatched work counters')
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
    version=1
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
                capsule=False
                if value.get('schema')=='bridge-site-v1':
                    capsule=('handoff' in value and read(root/'plan.json')['inputs']['runtime']
                             =='task_families.capsule_repair_v1.task')
                    version=max(version,3 if capsule else 2)
                sec=read(timer)['seconds']
                require(read(timer)['role']==role and type(sec) in (float,int) and math.isfinite(sec)
                        and sec>=0 and files[str(path.relative_to(root))]==sha(path)
                        and files[timer.name]==sha(timer),'Bad role or time')
                counts=capsule_work(value,folder,role) if capsule else measure(value,folder)
                rows[name]=dict(grade_seconds=sec,source=sha(path),timer=sha(timer),**counts)
            records.append(dict(trial=trial,branch=item.get('branch','primary'),provider=item['provider'],
                                grades=rows))
    return dict(schema=f'role-work-v{version}',prefix=sha(ROOT/f'inventory-{n:04d}.json'),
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
