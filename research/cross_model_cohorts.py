"""Reconcile the primary checkpoint, bounded local challenges and fresh industrial branches."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from research import cross_model_continuation as follow
from research import cross_model_validation_report as validation
from research import cross_model_lineage as lineage
from research.cross_model_checkpoint import HOME,dump,read,sha,require,RATES
from research.cross_model_v1 import exchange
from research.cross_model_v1.episode import save

ROOT=HOME/'paired-study'
DIR=ROOT/'continuation'


def export(home,count):
    directory=home/'continuation'
    scope=read(directory/'plan.json')
    require(scope==follow.plan(home),'Conditions changed')
    dump(DIR/'scope.json',scope)
    for gate in ('fifo-gate','trim-gate'):
        for item in ('plan','controls'):
            dump(DIR/gate/(item+'.json'),read(home/gate/(item+'.json')))
    for slot in scope['schedule'][:count]:
        key=slot['trial']
        trial=directory/key
        require(follow.status(directory,slot,sha(DIR/'scope.json'))=='sealed','Incomplete follow-up')
        r=read(trial/'projection.json')
        require(r['audit']==read(trial/'result.json') and r['plan']==sha(trial/'plan.json'),'Unbound trial')
        dump(DIR/'training'/(key+'.json'),r)
        if r['audit']['submitted']:
            grade=read(trial/'reserved.json')
            held=read(trial/'evaluation.json')
            require(held==dict(trial=key,source=r['audit']['source'],receipt=sha(trial/'reserved.json'),
                    category=grade['category'],reward=grade['reward']) and held['source']==grade['source_sha256'],
                    'Unbound evaluation')
            dump(DIR/'evaluation'/(key+'.json'),held)


def gates(scope):
    require(scope['schema']=='repair-real-stimuli-v1' and scope['source']==sha(follow.__file__) and
            scope['schedule']==list(follow.schedule()) and scope['models']==follow.MODELS
            and scope['limits']==follow.LIMITS and set(scope['tasks'])==set(follow.ORIGINS),
            'Unmatched follow-up protocol')
    stats={}
    for name,module in [('fifo-gate',follow.fifo),('trim-gate',follow.trim)]:
        location=DIR/name
        path=location/'plan.json'
        spec=read(path)
        report=read(location/'controls.json')
        require(report['plan']==sha(path) and spec['policy']==scope['policy']
                and sha(location/'controls.json')==scope['gates'][name],'Different gate')
        if module is follow.fifo:
            require(spec['lab']==sha(module.edit.OUTPUT)
                    and spec['sources']=={p.name:sha(p) for p in module.FILES},'Changed FIFO validator')
        else:
            require(spec['origins']==sha(ROOT/'trim-starts.json')
                    and spec['methods']=={p.name:sha(p) for p in module.SOURCES},'Changed trim validator')
        require(spec['model_calls']==0 and spec['concurrency']==1, 'Unexpected gate calls')
        jobs=spec.get('jobs',spec.get('checks'))
        parents=follow.fifo.SCHEDULE if module is follow.fifo else follow.trim.TRIALS
        require(len(jobs)==len(report['results'])==len(parents)*8,'Missing control')
        indices=set()
        total=Counter()
        sources=set()
        for job,row in zip(jobs,report['results']):
            parent=job.get('parent',job.get('trial'))
            label=job['label']
            expected=({'parent':0,'repair':1,'over_budget':None,'short':None} if module is follow.fifo
                      else {'long':0,'collision':0,'enough':1,'old_capture':None})
            m=row['metrics']
            require(job.items()<=row.items() and parent in parents and job['role'] in ('public','terminal')
                    and job['target']==expected[label]==m['reward'],'Changed target')
            indices.add((parent,label,job['role']))
            if m['reward'] is None:
                require(m['category']=='invalid_submission' and 'evidence_sha256' not in m,'Scope bypass')
                total['invalid']+=1
            else:
                require(m['checked']>0 and m['vcs'] and m['evidence_sha256'] not in sources and
                        m['category']==('pass' if m['reward'] else 'insufficient_detection'),'No evidence')
                sources.add(m['evidence_sha256'])
                total.update(compiles=1,simulations=1,checked=m['checked'])
                for k in ('compile_seconds','simulation_seconds','wall_seconds'):
                    total[k]+=m[k]
        require(len(indices)==len(jobs) and len(sources)==12,'Repeated control or wrong scope')
        stats[name]=dict(total)
    return stats


def extra(slot,scope):
    k=slot['trial']
    row=read(DIR/'training'/(k+'.json'))
    parent=slot['parent']
    meta=scope['tasks'][parent]
    initial={k:sha256(v.encode()).hexdigest() for k,v in row['initial'].items()}
    with TemporaryDirectory() as tmp:
        identity=Path(tmp)/'binding.json'
        save(identity,dict(scope=sha(DIR/'scope.json'),material=meta))
        require(row['plan']==sha(identity) and row['task']==meta['task'] and row['trial']==k
                and meta['scripted_public']==['FAIL','INVALID','PASS'] and meta['model_starts']==0
                and row['limits']==scope['limits'] and row['feedback']=='category'
                and row['provider']==slot['provider'] and initial==meta['visible'],'Protocol mismatch')
    info=exchange.analyze(row)
    require(info['server_models']==[scope['models'][slot['provider']]],'Wrong service')
    return row,info


def inventory(n,count):
    require(n>=50 and 0<=count<=10,'Needs the parent checkpoint')
    prior=lineage.review(n)
    require(prior==read(ROOT/f'lineage-{n:04d}.json'),'Incorrect primary index')
    data=validation.aggregate(6)
    require(data==read(validation.OUT/'results-06.json'),'Incorrect validation index')
    scope=read(DIR/'scope.json')
    stats=gates(scope)
    groups={k:g for g,ids in read(HOME/'history-map.json')['keep_together'].items() for k in ids}
    rows=prior['rows'][:]
    parents={r['trial']:r for r in rows}
    trials=[]
    for r in data['rows']:
        row=read(validation.OUT/'training'/(r['trial']+'.json'))
        origin={'word':'deepseek-067aa831e39bbfb5c6bd-01','witness':'deepseek-setup_bypass',
                'rffe':'deepseek-0689fce147361adc21ce-01'}[r['arm']]
        trials.append((row,exchange.analyze(row),parents[origin]['keep_together'],'validation',
                       dict(trial=origin,kind='paired_failure_group')))
    for slot in scope['schedule'][:count]:
        row,info=extra(slot,scope)
        key=slot['parent']
        if key in parents:
            p=parents[key]
            require(p['reward']==0 and p['final']==scope['tasks'][key]['visible']['tests.json'],'Wrong parent')
            group=p['keep_together']
            link=dict(trial=key,kind='failed_probe')
        else:
            p=read(ROOT/'trim-starts.json')['results'][key]
            require(p['initial']==scope['tasks'][key]['visible']['tests.json'],'Wrong trim start')
            group=groups[p['base']]
            link=None
        trials.append((row,info,group,'continuation',link))
    cost=Counter()
    for row,info,group,branch,link in trials:
        record=lineage.annotate(info,row,group,branch,link)
        if branch=='continuation':
            record['parent_condition']=next(s['parent'] for s in scope['schedule'] if s['trial']==row['trial'])
        rows.append(record)
        a,b=RATES[info['provider']]
        cost[branch]+=a*info['prompt_tokens']+b*info['completion_tokens']
    require(len(rows)==len({r['trial'] for r in rows}),'Repeated trial')
    return dict(schema='cross-model-cohorts-v1',primary=n,continuation=count,validation=6,
                records=prior['records']+len(trials),
                available_tool_trajectories=prior['available_tool_trajectories']+len(trials),
                controller=sha(DIR/'scope.json'),gates=stats,
                undiscounted_micro_cny_supplement=cost,pending=scope['schedule'][count:],
                **lineage.combine(rows))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('n',type=int)
    parser.add_argument('count',type=int)
    parser.add_argument('--export-from',type=Path)
    args=parser.parse_args()
    if args.export_from:
        export(args.export_from,args.count)
    result=inventory(args.n,args.count)
    out=ROOT/f'cohorts-{args.n:04d}-{args.count:02d}.json'
    if args.export_from:
        dump(out,result)
    require(read(out)==result,'Different cumulative audit')
    print(result['records'],result['available_tool_trajectories'],result['by_branch']['validation'],
          result['by_branch'].get('continuation'))
