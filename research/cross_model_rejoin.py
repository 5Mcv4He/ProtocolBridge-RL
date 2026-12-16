"""Require an observed recovery before rejoining. The interrupted request remains unresolved."""
from collections import Counter
from pathlib import Path

from research import cross_model_service_hold as hold, cross_model_rate as rate
from research.cross_model_checker_retest import (NAME, status, material)
from research import cross_model_checker_retest as checker
from research.cross_model_v1 import campaign as c, bindings, exchange, episode
from research.cross_model_v1.episode import save, sha, read
from research.cross_model_v1.transport import MODELS, LIMITS, require, digest

PROVIDER='qwen'


def service(home,ready):
    """Count every extra availability probe, reserving missing usage separately."""
    files=sorted(home.glob('availability-*.json'))
    require(files==[home/f'availability-{i+1:02d}.json' for i in range(len(files))] and len(files)>=2,
            'Missing service probe')
    original=read(files[0])
    total=Counter()
    last=original['ended']
    for f in files[1:]:
        p=read(f)
        require(p['request']==original['request'] and p['test']=='availability only'
                and p['ended']>=p['started']>last,'Unmatched service probe')
        last=p['ended']
        if ready and f==files[-1]:
            total.update(rate.probe_cost(f))
        else:
            require(p['status']==400 and p['error']['code']=='Arrearage' and 'response' not in p,
                    'Unknown service response')
            total.update(rate.allowance(p['request']))
            total['pending_costs']+=1
    return total


def checker_meter(home):
    proof=hold.interruption(home)
    require(proof==read(home/'checker-amendment.json')['hold'],'Changed rejected request')
    total=Counter(starts=1,pending_costs=1)
    total.update(proof['reserve'])
    directory=home/NAME
    for folder in directory.glob('qwen-*'):
        if folder.name==hold.HOLD:
            continue
        total['starts']+=1
        for event in folder.glob('api-*.json'):
            p,o,t=c.metering(read(event)['response'])
            total.update(prompt=p,output=o,tokens=t,requests=1)
    return total


def rejoin(home):
    prior=hold.amendment(home)
    require(read(home/'checker-amendment.json')==prior,'Unmatched prior hold')
    root=home/NAME
    for slot in prior['schedule']:
        require(status(root,slot,prior['plan'])=='sealed','Unfinished first service')
    spec=read(root/'plan.json')
    schedule=[s for s in spec['schedule'] if s['provider']==PROVIDER and s['trial']!=hold.HOLD]
    require(len(schedule)==5 and service(home,True)['requests']==1,'No confirmed recovery')
    return dict(schema='checker-service-resumption-v1',provider=PROVIDER,plan=prior['plan'],
                hold=sha(home/'checker-amendment.json'),schedule=schedule,
                service=[sha(f) for f in sorted(home.glob('availability-*.json'))],
                validator=sha(__file__),rule='Skip the rejected request. Run remaining original slots once.')


def execute(home,monitor,originals):
    root=home/NAME
    plan=root/'plan.json'
    policy=home/'paired-policy.json'
    cfg=read(policy)
    capacity=c.resource_check(monitor,cfg)
    proof=home/'checker-rejoin.json'
    with c.exclusive(home/'primary'), c.exclusive(root):
        update=rejoin(home)
        require(read(proof)==update,'Different continuation')
        spec=checker.qualify(home,monitor,originals)
        require(read(plan)==spec and cfg['mode']=='paired' and read(home/'primary/policy.json')==cfg and
                Path(cfg['root']).resolve()==(home/'primary').resolve() and sha(home/'bundle.json')==cfg['bindings'],
                'Historical scope mismatch')
        anchor=sha(plan)
        provider=update['provider']
        c.endpoint(provider)
        budget=cfg['providers'][provider]
        for slot in update['schedule']:
            if status(root,slot,anchor)=='sealed':
                continue
            record=spec['records'][slot['index']]
            task,files,g=material(record)
            def guard(body,starting=False):
                require(sha(plan)==anchor and read(proof)==update==rejoin(home) and
                        sha(policy)==spec['policy'] and cfg['source_files']==c.code() and c.unchanged(cfg) and
                        all(sha(f)==spec['sources'][Path(f).name] for f in checker.TOOLS) and
                        sha(checker.old.OUTPUT)==spec['inventory'],'Changed checker plan')
                local=checker_meter(home)
                total=checker.prior.used(home,provider)+service(home,True)+local
                require(total['starts']+int(starting)<=budget['max_starts'],'Start limit')
                c.reserve(budget,total,body)
                c.reserve(dict(budget,max_micro_cny=spec['max_micro_cny_per_provider'],
                               reported_tokens_stop=spec['reported_tokens_stop_per_provider']),local,body)
            guard(dict(max_tokens=LIMITS['output_per_response']),True)
            capacity(dict(kind='finite',public_tests=task['public_tests']))
            folder = root/slot['trial']
            folder.mkdir()
            save(folder/'slot.json',dict(slot=slot,scope=anchor))
            save(folder/'plan.json',dict(scope=anchor,material=record))
            episode.run(folder,task,files,g,provider,c.live(folder,provider,guard))
            result = episode.review(folder,task,files,g,provider,bindings.Finite.replay)
            require(result['server_models']==[MODELS[provider]] and (result['reward'] in (0,1)
                    or result['category'] in ('agent_incomplete','invalid_submission')),'Needs review')
            save(folder/'result.json',result)
            row = exchange.project(folder,slot['trial'],task,provider,result,starter=files[task['deliverable']])
            exchange.replay(row)
            save(folder/'projection.json',row)
            if result['submitted']:
                held = read(folder/'reserved.json')
                require(held['source_sha256']==result['source'],'Different evaluation file')
                save(folder/'evaluation.json',dict(trial=slot['trial'],source=result['source'],
                     receipt=sha(folder/'reserved.json'),reward=held['reward'],category=held['category']))
            save(folder/'completion.json',dict(result_sha256=sha(folder/'result.json'),
                                               evidence_files=c.evidence_files(folder)))
            print(slot['trial'],result['category'],result['reported_tokens'],flush=True)
