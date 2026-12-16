"""Adaptive paired follow-up. Only the last tested failure of each source episode is eligible."""
from pathlib import Path
from research.cross_model_append import extract,produce,Bound,PARENT,ROOT
from research.cross_model_v1 import campaign as c, episode, exchange
from research.cross_model_v1.episode import read,sha,save
from research.cross_model_v1.transport import MODELS, LIMITS, require
from research.bridge_phase.window import metered,status
from research import cross_model_append as append


def qualify(proofs,info):
    rows=[v for v in proofs if v['origin']==info['source']]
    require(len(rows)==9 and len({v['receipt'] for v in rows})==9,'Incomplete controls')
    for arm in ('positive','negative','invalid'):
        controls=[v for v in rows if v['arm']==arm]
        require({v['role'] for v in controls}=={'public','terminal','heldout'}
                and len({v['source_sha256'] for v in controls})==1,'Unpaired controls')
        for v in controls:
            if arm=='invalid':
                require(v['reward'] is None and v['category']=='invalid_submission'
                        and 'compile_exit' not in v,'Invalid plan executed')
                continue
            require(v['compile_exit']==0 and v['simulation_exit']==0 and v['reward'] in (0,1),
                    'Missing simulated contrast')
            if v['role']!='heldout':
                require(v['reward']==int(arm=='positive') and
                        v['distinct_signatures']==(6 if arm=='positive' else 5),
                        'Missing signature contrast')


def scope(policy,admission):
    trials=[]
    evidence=read(admission)
    require(len(evidence)==18,'Missing acceptance records')
    for parent in MODELS:
        info=extract(parent)
        qualify(evidence,info)
        for service in (list(MODELS) if parent=='deepseek' else list(MODELS)[::-1]):
            trials.append(dict(trial=service+'-extend-'+info['source'][:12],provider=service,
                               parent=parent,source=info['source']))
    return dict(stage='adaptive-append',question='Can either service complete the fixed failed prefix in one additional row?',
                pairing='identical visible prefix, model origin withheld',policy=sha(policy),admission=sha(admission),
                workflow=sha(__file__),parent_condition=PARENT,adapter=sha(append.__file__),
                simulator_concurrency=1,limits=LIMITS,models=MODELS,schedule=trials,
                stage_tokens_per_provider=120000,stage_micro_cny_per_provider=1800000,
                stop='Stop on drift, missing receipts or limit. Each slot once, no replacements.')


def execute(primary,aux,policy,bundle,admission,monitor):
    path=aux/'append-scope.json'
    plan=read(path)
    anchor=sha(path)
    cfg=read(policy)
    require(plan==scope(policy,admission) and primary.resolve()==Path(cfg['root']).resolve()
            and read(primary/'policy.json')==cfg and c.code()==cfg['source_files'] and c.unchanged(cfg)
            and sha(bundle)==cfg['bindings'] and cfg['mode']=='paired','Mismatched campaign')
    entries,matrix=c.inventory(ROOT.parent/'registry')
    base=next(s for s in matrix if s['task']==PARENT)
    row=entries[base['condition']]
    task,_,backend,review=c.resolve(row,read(bundle)['activities'][PARENT])
    capacity=c.resource_check(monitor,cfg)
    with c.exclusive(primary),c.exclusive(aux):
        for slot in plan['schedule']:
            if status(aux,slot,anchor)=='sealed':
                continue
            provider=slot['provider']
            parent=slot['parent']
            info=extract(parent)
            require(slot['source']==info['source'],'Wrong origin')
            grader=Bound(backend,review,info)
            budget=cfg['providers'][provider]
            def check(body):
                require(sha(path)==anchor and sha(policy)==plan['policy'] and sha(admission)==plan['admission']
                        and sha(bundle)==cfg['bindings'] and sha(__file__)==plan['workflow']
                        and sha(append.__file__)==plan['adapter'] and c.unchanged(cfg),'Drift')
                used=metered(primary,aux,provider)
                require(used['starts']<=budget['max_starts'],'Joint start ceiling')
                c.reserve(budget,used,body)
                local=c.Counter()
                for prior in plan['schedule']:
                    if prior['provider']==provider:
                        for f in (aux/prior['trial']).glob('api-*.json'):
                            a,b,t=c.metering(read(f)['response'])
                            local.update(prompt=a,output=b,tokens=t)
                c.reserve(dict(budget,max_micro_cny=plan['stage_micro_cny_per_provider'],
                               reported_tokens_stop=plan['stage_tokens_per_provider']),local,body)
            require(metered(primary,aux,provider)['starts']<budget['max_starts'],'No remaining starts')
            c.endpoint(provider)
            check(dict(max_tokens=LIMITS['output_per_response']))
            capacity(row)
            d=aux/slot['trial']
            d.mkdir()
            save(d/'slot.json',dict(slot=slot,scope=anchor))
            task=produce(d/'starter',parent)
            files={k:d/'starter'/k for k in ('spec.md','tests.json')}
            save(d/'plan.json',dict(scope=anchor,condition=slot,starter={k:sha(v) for k,v in files.items()}))
            episode.run(d,task,files,grader,provider,c.live(d,provider,check))
            result=episode.review(d,task,files,grader,provider,Bound.review)
            require(result['server_models']==[MODELS[provider]] and (result['reward'] in (0,1)
                    or result['category'] in ('agent_incomplete','invalid_submission')),'Unexpected verdict')
            save(d/'result.json',result)
            item=exchange.project(d,slot['trial'],task,provider,result,starter=files['tests.json'])
            save(d/'projection.json',item)
            if result['submitted']:
                held=read(d/'reserved.json')
                require(held['source_sha256']==result['source'],'Changed evaluation identity')
                save(d/'evaluation.json',dict(trial=slot['trial'],source=result['source'],
                     receipt=sha(d/'reserved.json'),reward=held['reward'],category=held['category']))
            save(d/'completion.json',dict(result_sha256=sha(d/'result.json'),evidence_files=c.evidence_files(d)))
            print(slot['trial'],result['category'],result['reported_tokens'],flush=True)
