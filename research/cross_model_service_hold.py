"""Preserve the interrupted historical checker slot. Never reissue that first request."""
from pathlib import Path
from tempfile import TemporaryDirectory

from research import cross_model_checker_retest as checker
from research.cross_model_v1 import campaign as c, episode, exchange
from research.cross_model_v1.episode import read, save, sha
from research.cross_model_v1.transport import MODELS, LIMITS, digest, require, solve
from research.cross_model_rate import allowance
from research.cross_model_checker_retest import material, used, bindings, NAME, status

HOLD = 'qwen-checker-0'


def interruption(home):
    root = home/NAME
    folder = root/HOLD
    spec = read(root/'plan.json')
    slot = spec['schedule'][1]
    pin = sha(root/'plan.json')
    require(slot==dict(trial=HOLD,provider='qwen',index=0) and
            read(folder/'slot.json')==dict(slot=slot,scope=pin) and
            read(folder/'plan.json')==dict(scope=pin,material=spec['records'][0]),'Wrong interrupted condition')
    require([f.name for f in folder.glob('api-*.json')]==['api-01.json'] and
            not any((folder/name).exists() for name in ('completion.json','terminal.json','result.json','stop.json')),
            'Unexpected activity')
    event = read(folder/'api-01.json')
    log = home/'checker-live.log'
    probe = read(home/'availability-02.json')
    require(set(event)=={'request','started'} and log.read_text().strip().endswith('HTTP Error 400: Bad Request')
            and probe['started']>=event['started'] and probe['status']==400
            and probe['test']=='availability only' and probe['error']['code']=='Arrearage'
            and probe['request']==read(home/'availability-01.json')['request']
            and 'response' not in probe,'Different service evidence')
    task,files,_ = material(spec['records'][0])

    class Interrupted(Exception):
        pass

    def stop(index,request,timeout):
        require(index==1 and request==event['request'],'Rejected request changed')
        raise Interrupted

    with TemporaryDirectory() as tmp:
        session = episode.start(Path(tmp),task,files,None)
        try:
            solve(session,'qwen',stop,clock=lambda:0)
        except Interrupted:
            pass
        require(session.actions==0 and not session.submitted and
                sha(session.out/'session.json')==sha(folder/'session/session.json') and
                all(sha(folder/'work'/name)==sha(path) for name,path in files.items()),'Unexpected tool or file')
    return dict(trial=HOLD,request=digest(event['request']),http_status=400,reported_usage=None,
                reserve=allowance(event['request']),reward=None,model_response=False,actions=0,
                evidence=digest(c.evidence_files(folder)),log=sha(log),probe=sha(home/'availability-02.json'),
                separate_probe_error='Arrearage',probe_reserve=allowance(probe['request']))


def amendment(home):
    root = home/NAME
    spec = read(root/'plan.json')
    return dict(schema='single-provider-continuation-v1',provider='deepseek',plan=sha(root/'plan.json'),
                hold=interruption(home),validator=sha(__file__),mode='Retain original order within provider. No replacement.',
                schedule=[s for s in spec['schedule'] if s['provider']=='deepseek'])


def continue_checkers(home,monitor,originals):
    root=home/NAME
    plan=root/'plan.json'
    policy=home/'paired-policy.json'
    cfg=read(policy)
    capacity=c.resource_check(monitor,cfg)
    proof=home/'checker-amendment.json'
    with c.exclusive(home/'primary'), c.exclusive(root):
        update=amendment(home)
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
            record = spec['records'][slot['index']]
            task,files,g=material(record)
            def guard(body):
                require(sha(plan)==anchor and read(proof)==update and sha(__file__)==update['validator'] and
                        sha(policy)==spec['policy'] and cfg['source_files']==c.code() and c.unchanged(cfg) and
                        all(sha(f)==spec['sources'][Path(f).name] for f in checker.TOOLS) and
                        sha(checker.old.OUTPUT)==spec['inventory'],'Changed checker plan')
                total=used(home,provider)
                require(total['starts']<=budget['max_starts'],'Start limit')
                c.reserve(budget,total,body)
                c.reserve(dict(budget,max_micro_cny=spec['max_micro_cny_per_provider'],
                               reported_tokens_stop=spec['reported_tokens_stop_per_provider']),c.meter(root,provider),body)
            require(used(home,provider)['starts']<budget['max_starts'],'No remaining starts')
            guard(dict(max_tokens=LIMITS['output_per_response']))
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
