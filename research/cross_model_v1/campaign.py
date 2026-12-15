"""Serial, fail-closed execution of a pre-registered matrix. No automatic paid retries."""
import argparse
from collections import Counter
import json
from pathlib import Path
import time

from environment.native_tools.package_batch import evidence_files
from environment.native_tools.run_v4 import unchanged
from scripts import activity_pool_v5 as pool, activity_replay_v2
from scripts.diagnostic_replay_v1 import replay as diagnostic
from task_families.production_lock import exclusive
from . import episode, exchange
from .episode import read, sha, save
from .registry import schedule
from .transport import require, digest, metering, live, endpoint, LIMITS, MODELS


def lines(path):
    return [json.loads(s) for s in path.read_text().splitlines()]


def inventory(directory):
    index = read(directory/'index.json')
    require(index['limits']==LIMITS and index['models']==MODELS and
            set(index['files'])=={'entries.jsonl','history.jsonl','matrix.jsonl'} and
            all(sha(directory/k)==v for k,v in index['files'].items()),'Inventory drift')
    entries = lines(directory/'entries.jsonl')
    matrix = lines(directory/'matrix.jsonl')
    require(matrix==list(schedule(entries)) and len(matrix)==len({r['trial'] for r in matrix}),
            'Matrix differs from planned order or repeats an identity')
    return {r['condition']:r for r in entries},matrix


def resolve(row,z):
    require(row['kind']=='activity' and not row['alias'] and row['status']=='qualified','Unqualified profile')
    trial, = z['trials']
    require((trial['task_id'],z['runtime'],z['base_task_id'],z['goal'],z['feedback'])==
            (row['task_id'],row['runtime'],row['base'],row['goal'],'category') and
            unchanged(z),'Binding mismatch')
    if z['runtime'] in pool.ENGINES:
        pool.resolve(z)
        module = pool.ENGINES[z['runtime']]
    else:
        module,_ = pool.previous._resolve(z,[row])
    folder = Path('tasks')/row['task_id']
    files = {'spec.md':folder/'spec.md',row['file']:folder/'workspace'/row['file']}
    require(all(z['source_files'][str(f)]==sha(f)==row[key] for f,key in zip(files.values(),('spec','initial'))),
            'Input changed')
    task = dict(task_id=row['task_id'],deliverable=row['file'])
    check = activity_replay_v2.serial if module is activity_replay_v2.uart else getattr(module,'replay',diagnostic)
    return task,files,module.bind(z),check


def meter(root,provider):
    total = Counter()
    for d in root.glob(provider+'-*'):
        if not d.is_dir():
            continue
        total['starts']+=1
        for f in d.glob('api-*.json'):
            item = read(f)
            require('response' in item,'Unresolved request. Reconcile before spending.')
            prompt,output,tokens = metering(item['response'])
            total.update(prompt=prompt,output=output,tokens=tokens,requests=1)
    return total


def reserve(policy, used, body):
    """Conservative estimates before sending. These are not provider-side hard spending limits."""
    require(time.time()<policy['deadline_utc_seconds'],'Expired')
    n = len(json.dumps(body,ensure_ascii=False).encode())+4096
    output = body['max_tokens']
    require(used['tokens']+n+output<=policy['reported_tokens_stop'],'Token reserve')
    cost = ((used['prompt']+n)*policy['input_micro_cny']+
            (used['output']+output)*policy['output_micro_cny'])
    require(cost<=policy['max_micro_cny'],'Cost reserve')


def inspect_trial(folder,slot,policy_hash):
    if not folder.exists():
        return 'pending'
    if not (folder/'completion.json').is_file():
        return 'review_required'
    seal = read(folder/'completion.json')
    require(read(folder/'slot.json')==dict(slot=slot,policy=policy_hash)
            and seal['evidence_files']==evidence_files(folder)
            and seal['result_sha256']==sha(folder/'result.json'),'Damaged trial')
    return 'sealed'


def execute(path, root, directory, bindings, provider, monitor, batch):
    """monitor checks deployment, free resources and serial availability for each new trial."""
    policy = read(path)
    h = sha(path)
    require(provider in MODELS and sha(directory/'index.json')==policy['index'] and
            sha(bindings)==policy['bindings'] and unchanged(policy) and
            policy['source_files'].items()>=code().items(),'Unfrozen environment')
    budget = policy['providers'][provider]
    require(all(type(budget[k]) is int and budget[k]>0 for k in
            ('max_starts','max_micro_cny','reported_tokens_stop','input_micro_cny',
             'output_micro_cny','deadline_utc_seconds')),'No approved budget')
    require(budget['input_micro_cny']>={'deepseek':2,'qwen':10}[provider]
            and budget['output_micro_cny']>={'deepseek':8,'qwen':30}[provider],'Unsafe tariff')
    require(type(batch) is int and batch>0,'Invalid batch')
    entries,matrix = inventory(directory)
    configs = read(bindings)
    accepted = {r['task_id']:r for r in pool.catalog(compact=True)}
    with exclusive(root):
        anchor = root/'policy.json'
        if not anchor.exists():
            require(not any(root.glob('*-*')),'Unidentified previous work')
            save(anchor,policy)
        require(read(anchor)==policy,'Different campaign')
        seen = Counter()
        ready = []
        for slot in matrix:
            row = entries[slot['condition']]
            if slot['provider']!=provider or row['task_id'] not in policy['enabled']:
                continue
            require(row['kind']=='activity' and accepted[row['task_id']].items()<=row.items(),'Stale entry')
            status = inspect_trial(root/slot['trial'],slot,h)
            require(status!='review_required','Unsealed attempt. Do not relaunch.')
            if status=='pending':
                ready.append((slot,row))
            seen[status]+=1
        require(len(ready)+seen['sealed']==len(set(policy['enabled']))*3,'Unknown selection')
        endpoint(provider)
        for slot,row in ready[:batch]:
            used = meter(root,provider)
            if used['starts']>=budget['max_starts']:
                break
            reserve(budget,used,dict(max_tokens=LIMITS['output_per_response']))
            require(sha(path)==h and unchanged(policy) and sha(bindings)==policy['bindings'],'Source drift')
            config = configs[row['task_id']]
            task,files,grader,check = resolve(row,config)
            monitor(row)
            d = root/slot['trial']
            d.mkdir()
            save(d/'slot.json',dict(slot=slot,policy=h))
            save(d/'plan.json',dict(inputs=row,profile=digest(config),budget=budget))
            def guard(body):
                reserve(budget,meter(root,provider),body)
            try:
                episode.run(d,task,files,grader,provider,live(d,provider,guard))
                audit = episode.review(d,task,files,grader,provider,check)
                require(unchanged(config) and unchanged(policy) and audit['server_models']==[MODELS[provider]]
                        and (audit['reward'] in (0,1) or audit['category'] in ('agent_incomplete','invalid_submission')),
                        'Review provider identity, source or rating')
                save(d/'result.json',audit)
                save(d/'completion.json',dict(result_sha256=sha(d/'result.json'),evidence_files=evidence_files(d)))
            except Exception as exc:
                save(d/'review-required.json',dict(error=type(exc).__name__,time=time.time()))
                raise
            print(slot['trial'],audit['category'],audit['reported_tokens'],flush=True)
    return meter(root,provider)


def code():
    sources = list(Path('research/cross_model_v1').glob('*.py'))
    sources += [Path('environment/native_tools')/(k+'.py') for k in
                ('controller','controller_v2','controller_v3','run_v4','package_batch')]
    sources += [Path('environment/artifact_task/session_v4.py'),Path('scripts/activity_pool_v5.py')]
    return {str(p):sha(p) for p in sources}
