"""Two kinds of constrained repair, using existing independent gates and the same primary meter."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from research import bridge_patch as patch, bridge_patch_review as industrial
from research import cross_model_prefix_repair as prefix, cross_model_witness_session as native
from research import cross_model_rate as rate
from research.bridge_phase.window import status
from research.cross_model_v1 import campaign as c, episode, exchange
from research.cross_model_v1.episode import read,sha,save
from research.cross_model_v1.transport import MODELS,LIMITS,require

BRIDGE = 'access'
ARMS = (*prefix.PARENTS, BRIDGE)
ROOT = prefix.ROOT
TOOLS = (__file__,prefix.__file__,prefix.witness.__file__,native.__file__,
         patch.__file__,industrial.__file__,patch.bridge_observer.__file__)
CONTROLS = (prefix.OUT,patch.BASE/'access-repair.json')


def schedule():
    return [dict(trial=f'{model}-recover-{i}',provider=model,arm=arm)
            for i,arm in enumerate(ARMS) for model in list(MODELS)[::-1 if i%2 else 1]]


def material(arm,folder):
    if arm==BRIDGE:
        industrial.write_inputs(folder)
        task=read(CONTROLS[1])['sources']
        return dict(task=task,inputs={p.name:sha(p) for p in folder.iterdir()})
    return prefix.produce(arm,folder)


def fixture(arm,model):
    """Scripted calls only. Check both providers' request shapes on each failed prefix."""
    g = prefix.Grader(arm)
    with TemporaryDirectory() as tmp:
        directory=Path(tmp)
        folder=directory/'starter'
        meta=material(arm,folder)
        files={k:folder/k for k in meta['inputs']}
        solution,=[k for k,cost in g.cost.items() if cost==g.limit]
        p,a,b=solution
        correct=json.dumps(dict(prefix=[p],false_alarm=a,miss=b))
        def edit(value):
            return ('edit',dict(file='witness.json',content=value))
        sequence=[('read',dict(file='spec.md')),('read',dict(file='witness.json')),('test',{}),
                  edit('{}'),('test',{}),edit(correct),('test',{}),('submit',{})]
        def send(i,request,timeout):
            name,args=sequence[i-1]
            call=dict(id=f'f-{i}',type='function',function=dict(name=name,arguments=json.dumps(args)))
            response=dict(id=f'f-{i}',model='fixture',choices=[dict(finish_reason='tool_calls',
                          message=dict(role='assistant',content=None,tool_calls=[call]))],
                          usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2))
            save(directory/f'api-{i:02d}.json',dict(request=request,response=response))
            return response
        episode.run(directory,meta['task'],files,g,model,send)
        audit=episode.review(directory,meta['task'],files,g,model,native.replay)
        checks=[e['observation']['status'] for e in read(directory/'session/trace.json')
                if e['executed'] and e['action']['tool']=='test' and e['observation_delivered']]
        require(checks==['FAIL','INVALID','PASS'] and audit['reward']==1 and audit['submitted']
                and read(directory/'reserved.json')['reward']==1,'Prefix replay mismatch')
        return dict(arm=arm,provider=model,public=checks,model_starts=0)


def scope(policy):
    require(read(prefix.OUT)==prefix.qualify(),'Wrong local controls')
    industrial.verify()
    with TemporaryDirectory() as tmp:
        tasks={a:material(a,Path(tmp)/a) for a in ARMS}
    return dict(schema='paired-recovery-v1',policy=sha(policy),schedule=schedule(),tasks=tasks,
                scripts=[fixture(a,m) for a in prefix.PARENTS for m in MODELS],
                controls={p.name:sha(p) for p in CONTROLS},sources={Path(p).name:sha(p) for p in TOOLS},
                question='Can either service repair a failed dual witness or restore a historical access release?',
                design='One independent request sequence per service and origin. No replacement. Compare within origin only.',
                variables=['tested failures','retest','submitted','reward','requests','reported tokens','elapsed seconds'],
                limits=LIMITS,models=MODELS,max_micro_cny_per_provider=2500000,
                reported_tokens_stop_per_provider=155000,max_industrial_builds=16,
                exclusions='No old reward changes. No private evaluations in training selection. No unrestricted bridge qualification.')


def used(home,provider):
    receipts={f.stem:read(f)['refused'] for f in (home/'interruptions').glob('*.json') if 'refused' in read(f)}
    total=rate.meter(home/'primary',provider,receipts)
    for name in ('read-phase','validation','continuation','recovery'):
        total.update(c.meter(home/name,provider))
    if provider=='qwen':
        total.update(rate.probe_cost(home/'availability-01.json'))
    return total


def execute(home,monitor,manifest,bridge):
    directory=home/'recovery'
    path=directory/'plan.json'
    policy=home/'paired-policy.json'
    cfg=read(policy)
    capacity=c.resource_check(monitor,cfg)
    with c.exclusive(home/'primary'), c.exclusive(directory):
        spec=read(path)
        anchor=sha(path)
        require(spec==scope(policy) and read(home/'primary/policy.json')==cfg and cfg['mode']=='paired'
                and Path(cfg['root']).resolve()==(home/'primary').resolve()
                and sha(home/'bundle.json')==cfg['bindings'],'Altered policy or study')
        industrial.recheck(bridge,manifest,home/'patch')
        for key in MODELS:
            c.endpoint(key)
        for slot in spec['schedule']:
            if status(directory,slot,anchor)=='sealed':
                continue
            provider=slot['provider']
            arm=slot['arm']
            budget=cfg['providers'][provider]
            def guard(body):
                require(sha(path)==anchor and sha(policy)==spec['policy'] and cfg['source_files']==c.code()
                        and c.unchanged(cfg) and all(sha(p)==spec['sources'][Path(p).name] for p in TOOLS)
                        and all(sha(p)==spec['controls'][p.name] for p in CONTROLS),'Changed runner')
                totals=used(home,provider)
                require(totals['starts']<=budget['max_starts'],'Start cap')
                c.reserve(budget,totals,body)
                c.reserve(dict(budget,max_micro_cny=spec['max_micro_cny_per_provider'],
                          reported_tokens_stop=spec['reported_tokens_stop_per_provider']),c.meter(directory,provider),body)
            require(used(home,provider)['starts']<budget['max_starts'],'No new position')
            guard(dict(max_tokens=LIMITS['output_per_response']))
            if arm==BRIDGE:
                capacity(dict(kind='generated',public_tests=4))
            folder=directory/slot['trial']
            folder.mkdir()
            save(folder/'slot.json',dict(slot=slot,scope=anchor))
            starter=folder/'starter'
            meta=material(arm,starter)
            require(meta==spec['tasks'][arm],'Different starter')
            save(folder/'plan.json',dict(scope=anchor,material=meta))
            if arm==BRIDGE:
                grader,audit=bridge,patch.replay
            else:
                grader,audit=prefix.Grader(arm),native.replay
            task=meta['task']
            files={name:starter/name for name in meta['inputs']}
            episode.run(folder,task,files,grader,provider,c.live(folder,provider,guard))
            result=episode.review(folder,task,files,grader,provider,audit)
            require(result['server_models']==[MODELS[provider]] and (result['reward'] in (0,1)
                    or result['category'] in ('agent_incomplete','invalid_submission')),'Needs review')
            save(folder/'result.json',result)
            row=exchange.project(folder,slot['trial'],task,provider,result,starter=files[task['deliverable']])
            exchange.replay(row)
            save(folder/'projection.json',row)
            if result['submitted']:
                held=read(folder/'reserved.json')
                require(held['source_sha256']==result['source'],'Different evaluation file')
                save(folder/'evaluation.json',dict(trial=slot['trial'],source=result['source'],
                     receipt=sha(folder/'reserved.json'),reward=held['reward'],category=held['category']))
            save(folder/'completion.json',dict(result_sha256=sha(folder/'result.json'),evidence_files=c.evidence_files(folder)))
            print(slot['trial'],result['category'],result['reported_tokens'],flush=True)
