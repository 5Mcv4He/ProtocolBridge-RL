"""Exploratory paired repairs under the primary meter, outside the frozen primary schedule."""
from pathlib import Path

from research.cross_model_v1 import campaign as c, episode, exchange
from research.cross_model_v1.transport import MODELS, LIMITS, require, digest
from research.cross_model_v1.episode import read,sha,save
from .generate import (HERE, PARENTS, STARTS, independent_schedule, development,
                       generate, Grader)
from .session import acceptance,review


def scope(policy,seed):
    admission=read(PARENTS/'phase-controls.json')
    checked=acceptance(seed)
    require(checked=={k:v for k,v in admission.items() if k!='challenge_review'},'Acceptance changed')
    slots=[]
    for index,arm in enumerate(STARTS):
        for model in list(MODELS)[::(-1 if index%2 else 1)]:
            slots.append(dict(provider=model,arm=arm,trial=model+'-'+arm))
    return dict(kind='adaptive-phase-repair',scope='one independent attempt per condition and provider',
                question='Do monitors reject the first wrong edge while accepting cancellation and overlap?',
                stop='No retry. Stop at drift, interruption, missing receipts, cap, or six starts.',
                conditions=checked['starts'],schedule=slots,models=MODELS,
                tools=['read','edit','test','submit'],limits=dict(LIMITS,tests=3),
                policy=sha(policy),per_provider_tokens=150000,per_provider_micro_cny=2000000,
                code={p.name:sha(p) for p in HERE.glob('*.py')},
                controls=sha(PARENTS/'phase-controls.json'),challenge=digest(independent_schedule(seed)))


def metered(root,aux,provider):
    return c.meter(root,provider)+c.meter(aux,provider)


def status(root,slot,anchor):
    out=root/slot['trial']
    if not out.exists():
        return 'pending'
    require(read(out/'slot.json')==dict(slot=slot,scope=anchor),'Unexpected slot')
    seal=read(out/'completion.json')
    require(seal['evidence_files']==c.evidence_files(out)
            and seal['result_sha256']==sha(out/'result.json'),'Unverified repair')
    return 'sealed'


def run(root,policy,primary,seed):
    path=root/'scope.json'
    plan=read(path)
    anchor=sha(path)
    cfg=read(policy)
    require(plan==scope(policy,seed) and read(primary/'policy.json')==cfg
            and primary.resolve()==Path(cfg['root']).resolve() and cfg['mode']=='paired'
            and cfg['source_files']==c.code() and c.unchanged(cfg),'Unbound policy')
    grade=Grader(development(),independent_schedule(seed))
    with c.exclusive(primary),c.exclusive(root):
        # Reconcile both meters before a request, including interrupted receipts.
        for provider in MODELS:
            metered(primary,root,provider)
            c.endpoint(provider)
        for slot in plan['schedule']:
            if status(root,slot,anchor)=='sealed':
                continue
            provider=slot['provider']
            arm=slot['arm']
            budget=cfg['providers'][provider]
            local=dict(budget,max_micro_cny=plan['per_provider_micro_cny'],
                       reported_tokens_stop=plan['per_provider_tokens'])
            def check(body):
                require(sha(path)==anchor and sha(policy)==plan['policy']
                        and sha(PARENTS/'phase-controls.json')==plan['controls']
                        and c.unchanged(cfg) and plan['code']=={p.name:sha(p) for p in HERE.glob('*.py')},
                        'Changed phase study')
                total=metered(primary,root,provider)
                require(total['starts']<=budget['max_starts'],'Start limit')
                c.reserve(budget,total,body)
                c.reserve(local,c.meter(root,provider),body)
            require(metered(primary,root,provider)['starts']<budget['max_starts'],'No start remaining')
            check(dict(max_tokens=LIMITS['output_per_response']))
            d=root/slot['trial']
            d.mkdir()
            save(d/'slot.json',dict(slot=slot,scope=anchor))
            info=generate(d/'starter',arm)
            require(info in plan['conditions'],'Different starting condition')
            task=info['task']
            files={k:d/'starter'/k for k in ('spec.md','checker.json')}
            save(d/'plan.json',dict(scope=anchor,condition=info))
            episode.run(d,task,files,grade,provider,c.live(d,provider,check))
            result=episode.review(d,task,files,grade,provider,review)
            require(result['server_models']==[MODELS[provider]] and (result['reward'] in (0,1)
                    or result['category'] in ('agent_incomplete','invalid_submission')),'Unreviewed outcome')
            save(d/'result.json',result)
            item=exchange.project(d,slot['trial'],task,provider,result,starter=files['checker.json'])
            save(d/'projection.json',item)
            if result['submitted']:
                held=read(d/'reserved.json')
                require(held['source_sha256']==result['source'],'Different evaluation candidate')
                save(d/'evaluation.json',dict(trial=slot['trial'],source=result['source'],
                     receipt=sha(d/'reserved.json'),reward=held['reward'],category=held['category']))
            save(d/'completion.json',dict(result_sha256=sha(d/'result.json'),evidence_files=c.evidence_files(d)))
            print(slot['trial'],result['category'],result['reported_tokens'],flush=True)
