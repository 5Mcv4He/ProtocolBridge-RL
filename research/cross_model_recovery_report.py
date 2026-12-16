"""Recover the initial file, receipt, and lineage of each matched repair. Keep held-out scores separate."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from research import cross_model_recovery as run, cross_model_cohorts as history
from research.cross_model_checkpoint import HOME, RATES, require, read, sha, dump
from research.cross_model_v1 import exchange, episode

OUT=run.ROOT/'recovery'


def export(home,count):
    directory=home/'recovery'
    plan=directory/'plan.json'
    spec=read(plan)
    require(run.scope(home/'paired-policy.json')==spec, 'Different study')
    dump(OUT/'scope.json',spec)
    require(sha(plan)==sha(OUT/'scope.json'), 'Changed export')
    for slot in run.schedule()[:count]:
        require(run.status(directory,slot,sha(plan))=='sealed','Missing completion')
        key=slot['trial']
        folder=directory/key
        r=read(folder/'projection.json')
        require(r['audit']==read(folder/'result.json') and r['plan']==sha(folder/'plan.json'),'Unbound projection')
        dump(OUT/'training'/(key+'.json'),r)
        for name,visible in [*r['public'].items(),('terminal',r['terminal'])]:
            path=folder/'session'/name/'result.json'
            if not r['audit']['submitted'] and name=='terminal':
                continue
            record=read(path)
            require(exchange.receipt(record)==visible,'Unbound grade')
            if slot['arm']==run.BRIDGE:
                dump(OUT/'activity'/key/(name+'.json'),record)
        if r['audit']['submitted']:
            held=read(folder/'evaluation.json')
            data=read(folder/'reserved.json')
            require(held==dict(trial=key,source=r['audit']['source'],receipt=sha(folder/'reserved.json'),
                    reward=data['reward'],category=data['category']) and data['source_sha256']==held['source'],
                    'Wrong secondary evaluation')
            dump(OUT/'evaluation'/(key+'.json'),held)


def validate(scope,slot):
    k=slot['trial']
    arm=slot['arm']
    row=read(OUT/'training'/(k+'.json'))
    meta=scope['tasks'][arm]
    with TemporaryDirectory() as tmp:
        plan=Path(tmp)/'plan.json'
        episode.save(plan,dict(scope=sha(OUT/'scope.json'),material=meta))
        require(sha(plan)==row['plan'] and run.material(arm,Path(tmp)/'start')==meta
                and row['trial']==k and row['provider']==slot['provider'] and row['task']==meta['task']
                and row['feedback']=='category' and row['limits']==dict(run.LIMITS,tests=meta['task']['public_tests'])
                and {f:sha256(v.encode()).hexdigest() for f,v in row['initial'].items()}==meta['inputs'],
                'Different domain, plan, tools or inputs')
        info=exchange.analyze(row)
        require(info['server_models']==[run.MODELS[slot['provider']]],'Different service')
        if arm==run.BRIDGE:
            inputs={sha256(raw).hexdigest():label for label,raw in run.patch.variants(run.industrial.source())}
            controls=read(run.CONTROLS[1])['controls']
        else:
            grader=run.prefix.Grader(arm)
        candidate=Path(tmp)/'candidate'
        current=row['initial'][meta['task']['deliverable']]
        for event in row['trace']:
            if not event['executed']:
                continue
            tool=event['action']['tool']
            if tool=='edit':
                current=event['action']['content']
            if tool not in ('test','submit'):
                continue
            role='public' if tool=='test' else 'terminal'
            name=f"public-{event['action_index']:02d}" if tool=='test' else 'terminal'
            observed=row['public'][name] if tool=='test' else row['terminal']
            candidate.write_bytes(current.encode())
            h=sha(candidate)
            require(h==observed['source_sha256'] and role==observed['evaluation_role'],'Incorrect file binding')
            if arm!=run.BRIDGE:
                require(exchange.receipt(grader.grade(candidate,Path(tmp)/name,role))==observed,'Prefix verdict drift')
                continue
            receipt=read(OUT/'activity'/k/(name+'.json'))
            require(exchange.receipt(receipt)==observed,'Receipt mismatch')
            if h not in inputs:
                require(receipt['reward'] is None and receipt['category']=='invalid_submission'
                        and 'pins' not in receipt,'Scope bypass')
                continue
            ctrl=controls[inputs[h]]
            pins=receipt['pins']
            require(receipt['reward']==ctrl['reward'] and pins['source']==h and pins['role']==role
                    and pins['compile_exit']==pins['simulation_exit']==0 and not pins.get('unresolved')
                    and receipt['verification_complete'] and pins['vcs']==ctrl['pins']['vcs']
                    and pins['cycle' if pins['first_violation'] else 'write_cross']>0
                    and all(pins[field]==ctrl['pins'][field] for field in
                            ('end','write_cross','stats','cancellations','transaction','cycle')
                            if field in ctrl['pins'])
                    and pins['first_violation']==ctrl['pins']['first_violation']
                    and pins['archive']!=ctrl['pins']['archive'],'Not an independent observation')
            if role=='terminal' and receipt['reward']==1:
                stats=receipt['independent']
                require(stats['source']==h and stats['cases']==22 and stats['checked']>0
                        and stats['cross']==576,'Missing bridge activity')
    return row,info


def inventory(n,count):
    require(0<=count<=len(run.schedule()) and n>=62,'Unexpected prefix')
    anchor=run.ROOT/f'cohorts-{n:04d}-10.json'
    prior=history.inventory(n,10)
    require(prior==read(anchor),'Different upstream audit')
    plan=OUT/'scope.json'
    spec=read(plan)
    require(spec['policy']==read(history.DIR/'scope.json')['policy'] and spec['schedule']==run.schedule()
            and spec['models']==run.MODELS and spec['limits']==run.LIMITS
            and spec['sources']=={Path(p).name:sha(p) for p in run.TOOLS}
            and spec['controls']=={p.name:sha(p) for p in run.CONTROLS},'Changed branch')
    run.industrial.verify()
    require(run.prefix.qualify()==read(run.prefix.OUT),'Prefix controls changed')
    groups={r['trial']:r['keep_together'] for r in prior['rows']}
    bases={k:g for g,items in read(HOME/'history-map.json')['keep_together'].items() for k in items}
    rows=[]
    totals=Counter()
    for slot in spec['schedule'][:count]:
        row,a=validate(spec,slot)
        if slot['arm']==run.BRIDGE:
            parent=None
            group=bases[row['task']['base_task_id']]
        else:
            origin=slot['arm']+'-isolate-witness'
            parent=dict(trial=origin,kind='failed_prefix')
            group=groups[origin]
        x=history.lineage.annotate(a,row,group,'recovery',parent)
        x.update(projection=sha(OUT/'training'/(x['trial']+'.json')),arm=slot['arm'])
        rows.append(x)
        u,v=RATES[slot['provider']]
        totals.update(requests=a['requests'],tests=a['tests'],tokens=a['reported_tokens'],
                      undiscounted_micro_cny=a['prompt_tokens']*u+a['completion_tokens']*v)
        totals[{1:'pass',0:'fail',None:'null'}[a['reward']]]+=1
    joined=history.lineage.combine(prior['rows']+rows)
    return dict(schema='paired-recovery-review-v1',primary=n,upstream=sha(anchor),scope=sha(plan),
                records=prior['records']+len(rows),
                available_tool_trajectories=prior['available_tool_trajectories']+len(rows),
                totals=totals,by_branch=joined['by_branch'],distinct_files=joined['distinct_files'],
                duplicate_files=joined['duplicate_files'],rows=rows,pending=spec['schedule'][count:])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('n',type=int)
    parser.add_argument('count',type=int)
    parser.add_argument('--export-from',type=Path)
    args=parser.parse_args()
    require(0<=args.count<=len(run.schedule()),'Outside scope')
    if args.export_from:
        export(args.export_from,args.count)
    report=inventory(args.n,args.count)
    out=OUT/f'summary-{args.n:04d}-{args.count:02d}.json'
    if args.export_from:
        dump(out,report)
    require(read(out)==report,'Different index')
    print(report['records'],report['available_tool_trajectories'],report['totals'])
