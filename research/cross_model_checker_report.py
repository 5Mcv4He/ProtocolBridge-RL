"""Export and audit the bounded checker study, including one rejected service request."""
import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research import cross_model_checker_retest as run, cross_model_service_hold as hold
from research import cross_model_rejoin as rejoin, cross_model_checker_retry as retry
from research import cross_model_family_split as split, cross_model_recovery_report as recovery
from research import cross_model_lineage as lineage
from research.cross_model_checkpoint import HOME, RATES, dump, read, sha, require
from research.cross_model_v1 import exchange, episode

ROOT = HOME/'paired-study'
OUT = ROOT/'checker-retest'
SUMMARY = OUT/'summary.json'


FINAL = OUT/'reconciled.json'


def released(spec, missing):
    service = read(OUT/'rejoin.json')
    extra = read(OUT/'retry.json')
    original, = [s for s in spec['schedule'] if s['trial']==missing['trial']]
    remaining = [s for s in spec['schedule'] if s['provider']=='qwen' and s!=original]
    require(service['plan']==sha(OUT/'scope.json') and service['provider']=='qwen'
            and service['validator']==sha(rejoin.__file__) and service['schedule']==remaining
            and service['hold']==read(OUT/'continuation.json')['validation'], 'Wrong continuation')
    require(extra['parent']==service['plan'] and extra['interrupted']==original['trial']
            and extra['slot']==dict(original,trial=retry.TRIAL)
            and extra['rejected_request']==missing['request'] and extra['service']==sha(OUT/'rejoin.json')
            and extra['limits']==spec['limits'] and extra['policy']==spec['policy']
            and extra['runner']==sha(retry.__file__), 'Wrong fresh attempt')
    return remaining+[extra['slot']]


def export(home, monitor, index, resumed=False):
    d = home/run.NAME
    spec = read(d/'plan.json')
    require(spec==run.qualify(home,monitor,read(index)),'Changed controls')
    update = hold.amendment(home)
    require(update==read(home/'checker-amendment.json'),'Different interruption')
    dump(OUT/'scope.json',spec)
    reject=update['hold']
    public={k:reject[k] for k in ('trial','request','http_status','reported_usage','reward',
                                   'model_response','actions','evidence')}
    dump(OUT/'continuation.json',dict(update,hold=public,validation=sha(home/'checker-amendment.json')))
    schedule = update['schedule']
    if resumed:
        for key, builder in [('rejoin',rejoin.rejoin), ('retry',retry.plan)]:
            receipt = read(home/f'checker-{key}.json')
            require(receipt==builder(home),'Changed release')
            dump(OUT/f'{key}.json', receipt)
        schedule = schedule+released(spec,public)
    for slot in schedule:
        anchor = sha(OUT/'retry.json') if slot['trial']==retry.TRIAL else sha(d/'plan.json')
        require(run.status(d,slot,anchor)=='sealed','Incomplete checker trial')
        key = slot['trial']
        folder = d/key
        record = spec['records'][slot['index']]
        task, files, g = run.material(record)
        result = episode.review(folder,task,files,g,slot['provider'],run.bindings.Finite.replay)
        require(result==read(folder/'result.json'),'Changed episode')
        row = exchange.project(folder,key,task,slot['provider'],result,starter=files[task['deliverable']])
        require(row==read(folder/'projection.json'),'Changed projection')
        dump(OUT/'training'/(key+'.json'),row)
        if result['submitted']:
            data = g.replay(folder/'reserved','heldout',result['source'])
            ev = read(folder/'evaluation.json')
            require(data==read(folder/'reserved.json') and ev==dict(trial=key,source=result['source'],
                    receipt=sha(folder/'reserved.json'),category=data['category'],reward=data['reward']),
                    'Different evaluation')
            dump(OUT/'evaluation'/(key+'.json'),ev)


def gates(spec):
    actual = Counter()
    require(len(spec['industrial'])==len(spec['records']),'Missing controls')
    for i,(record,proof) in enumerate(zip(spec['records'],spec['industrial'])):
        item = record['condition']
        require(proof['task']==item['task'] and proof['base']==item['base'] and proof['model_starts']==0
                and proof['provider']==spec['schedule'][2*i]['provider'],'Wrong control binding')
        controls = spec['controls'][item['task']]
        require(len(proof['checks'])==4,'Missing role')
        for r,(who,phase) in zip(proof['checks'],[('negative','public'),('alternate','public'),
                                                ('positive','terminal'),('positive','heldout')]):
            ok = who!='negative'
            require(r['compile_exit']==r['simulation_exit']==0 and r['source_sha256']==controls[who]
                    and r['phase']==phase and r['reward']==int(ok)
                    and r['category']==('pass' if ok else 'transition_mismatch')
                    and (not ok or r['verification_complete']),'Invalid witness')
            actual.update(compiles=1,simulations=1,compile_seconds=r['compile_seconds'],
                          simulation_seconds=r['simulation_seconds'])
    return actual


def inventory(resumed=False):
    upstream = ROOT/'recovery/summary-0068-06.json'
    base = recovery.inventory(68,6)
    require(base==read(upstream),'Different prior audit')
    old = read(ROOT/'cohorts-0068-10.json')['rows']+base['rows']
    families=split.build()
    require(families==read(split.OUTPUT),'Changed ancestry')
    members={t:g for g,keys in families['keep_together'].items() for t in keys}
    prior=[dict(r,keep_together=families['remap'][r['keep_together']]) for r in old]
    scope=OUT/'scope.json'
    spec=read(scope)
    update=read(OUT/'continuation.json')
    require(spec==dict(run.design(scope),policy=spec['policy'],industrial=spec['industrial'])
            and spec['policy']==read(recovery.OUT/'scope.json')['policy'],'Wrong retest design')
    missing=update['hold']
    require(update['plan']==sha(scope) and update['validator']==sha(hold.__file__) and
            update['provider']=='deepseek' and update['schedule']==[s for s in spec['schedule'] if s['provider']=='deepseek'] and
            missing['trial']==hold.HOLD and missing['http_status']==400 and not missing['model_response']
            and missing['actions']==0 and missing['reward'] is None and missing['reported_usage'] is None
            and len(update['validation'])==64,'Changed provider hold')
    rows=[]
    counts=Counter()
    schedule = update['schedule']
    if resumed:
        require(read(SUMMARY)==inventory(), 'Original checkpoint changed')
        schedule = schedule+released(spec,missing)
    for slot in schedule:
        key=slot['trial']
        record=spec['records'][slot['index']]
        t=record['condition']
        task,files,_=run.material(record)
        path=OUT/'training'/(key+'.json')
        row=read(path)
        with TemporaryDirectory() as d:
            file=Path(d)/'plan.json'
            anchor = sha(OUT/'retry.json') if key==retry.TRIAL else sha(scope)
            episode.save(file,dict(scope=anchor,material=record))
            if key==retry.TRIAL:
                require(row['requests'][0]['request']==missing['request'], 'Retry has different first request')
            require(sha(file)==row['plan'],'Different episode plan')
        require(row['trial']==key and row['provider']==slot['provider'] and row['feedback']=='category'
                and row['limits']==run.LIMITS and row['task']==task
                and row['initial']=={k:p.read_bytes().decode() for k,p in files.items()},'Changed retest')
        info=exchange.analyze(row)
        require(info['server_models']==[run.MODELS[slot['provider']]],'Wrong provider')
        a=lineage.annotate(info,row,members[t['base']],run.NAME,None)
        rows.append(dict(a,projection=sha(path),history=record['plan'],base=t['base']))
        u,v=RATES[slot['provider']]
        counts.update(responses=1,requests=info['requests'],tests=info['tests'],tokens=info['reported_tokens'],
                      undiscounted_micro_cny=info['prompt_tokens']*u+info['completion_tokens']*v)
    combined=lineage.combine(prior+rows)
    summary = dict(schema='checker-retest-report-v1',upstream=sha(upstream),groups=sha(split.OUTPUT),
                scope=sha(scope),continuation=sha(OUT/'continuation.json'),controls=gates(spec),
                records=base['records']+len(rows),available_tool_trajectories=base['available_tool_trajectories']+len(rows),
                interrupted_before_response=[missing['trial']],unstarted=[s for s in spec['schedule'] if s['provider']=='qwen' and s['trial']!=hold.HOLD],
                totals=counts,by_branch=combined['by_branch'],distinct_files=combined['distinct_files'],
                duplicate_files=combined['duplicate_files'],rows=rows)


    if resumed:
        summary.update(schema='checker-retest-reconciled-v1', prior=sha(SUMMARY), unstarted=[],
                       retry=sha(OUT/'retry.json'), rejoin=sha(OUT/'rejoin.json'))
    return summary


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--export-from',type=Path)
    cli.add_argument('--monitor',type=Path)
    cli.add_argument('--plan-index',type=Path)
    cli.add_argument('--resumed',action='store_true')
    args=cli.parse_args()
    target=FINAL if args.resumed else SUMMARY
    if args.export_from:
        export(args.export_from,args.monitor,args.plan_index,args.resumed)
    result=inventory(args.resumed)
    if args.export_from:
        dump(target,result)
    require(read(target)==result,'Different checker inventory')
    print(result['records'],result['available_tool_trajectories'],result['totals'])
