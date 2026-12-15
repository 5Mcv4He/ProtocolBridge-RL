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
from . import episode, exchange, bindings as adapters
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


PILOT = 'swd_turnaround_repair_v1'


def compatibility(provider, path, entries, configs):
    """Audit real private calls and three independent role receipts before pairing."""
    row, = [e for e in entries.values() if e['task_id']==PILOT]
    task,files,grader,replay = adapters.select(row,configs,None)
    d=Path(path)
    result=episode.review(d,task,files,grader,provider,replay)
    seal=read(d/'completion.json')
    require(result==read(d/'result.json') and seal['result_sha256']==sha(d/'result.json')
            and seal['evidence_files']==evidence_files(d),'Unsealed compatibility receipt')
    trace=read(d/'session/trace.json')
    calls={a['action']['tool'] for a in trace if a['executed']}
    require(calls=={'read','edit','test','submit'} and result['submitted']
            and result['reward'] in (0,1) and result['server_models']==[MODELS[provider]]
            and any(a['executed'] and a['action']['tool']=='test' and a['observation_delivered']
                    and a['observation']['status'] in ('PASS','FAIL') for a in trace),
            'Missing closed-loop compatibility evidence')
    for f in d.glob('api-*.json'):
        req=read(f)
        require(0<req['started']<=req['ended'] and req['response']['model']==MODELS[provider],
                'Incomplete service receipt')
    return sha(d/'completion.json')


def frontier(matrix,states):
    """Do not begin another repeat until both providers finish this sweep."""
    return min((s['repeat'] for s in matrix if states[s['trial']]!='sealed'),default=None)


def execute(path, root, directory, bindings, provider, monitor, batch):
    """monitor checks deployment, free resources and serial availability for each new trial."""
    policy = read(path)
    h = sha(path)
    require(read(path)==policy,'Policy changed while reading')
    require(provider in MODELS and sha(directory/'index.json')==policy['index'] and
            sha(bindings)==policy['bindings'] and unchanged(policy) and
            policy['source_files']==code(),'Unfrozen environment')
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
    active_keys = set(policy['enabled'])
    pilot=policy['mode']=='compatibility'
    require(policy['mode'] in ('compatibility','paired') and len(active_keys)==len(policy['enabled']),
            'Unregistered mode or duplicate selection')
    if pilot:
        require(active_keys=={PILOT} and set(policy['providers'])=={provider} and budget['max_starts']==1,
                'Compatibility is a single separate trial')
    else:
        require(set(policy['providers'])==set(MODELS),'Unpaired policy')
        for k in MODELS:
            proof=policy['compatibility'][k]
            require(compatibility(k,proof['folder'],entries,configs)==proof['seal'],'Changed pilot proof')
    require(Path(policy['root']).resolve()==root.resolve(),'Use the original run directory')
    matrix=[s for s in matrix if s['task'] in active_keys and
            (not pilot or s['provider']==provider and s['repeat']==1)]
    require({s['task'] for s in matrix}==active_keys and matrix,'Unknown task or empty selection')
    checked = adapters.qualify(configs) if any(r['kind']=='generated' and r['task_id'] in active_keys
                                               for r in entries.values()) else None
    if pilot:
        matrix=[dict(s,trial=provider+'-compatibility-swd') for s in matrix]
    with exclusive(root):
        anchor = root/'policy.json'
        if not anchor.exists():
            require(not any(root.glob('*-*')),'Unidentified previous work')
            save(anchor,policy)
        require(read(anchor)==policy,'Different campaign')
        known={s['trial'] for s in matrix}
        require(all(f.name in known for f in root.iterdir() if f.is_dir()),'Foreign attempt directory')
        states={s['trial']:inspect_trial(root/s['trial'],s,h) for s in matrix}
        require('review_required' not in states.values(),'Unsealed attempt. Do not relaunch.')
        sweep=frontier(matrix,states)
        ready = []
        for slot in matrix:
            row = entries[slot['condition']]
            if slot['provider']!=provider or slot['repeat']!=sweep:
                continue
            if row['kind']=='activity':
                require(accepted[row['task_id']].items()<=row.items(),'Stale entry')
            if states[slot['trial']]=='pending':
                ready.append((slot,row))
        if not ready:
            return meter(root,provider)
        endpoint(provider)
        for slot,row in ready[:batch]:
            used = meter(root,provider)
            if used['starts']>=budget['max_starts']:
                break
            reserve(budget,used,dict(max_tokens=LIMITS['output_per_response']))
            require(sha(path)==h and unchanged(policy) and sha(bindings)==policy['bindings'],'Source drift')
            task,files,grader,check = adapters.select(row,configs,checked)
            config = configs['activities'][row['task_id']] if row['kind']=='activity' else {'source_files':policy['source_files']}
            require(sha(files[task['deliverable']])==row['initial'] and sha(files['spec.md'])==row['spec']
                    and task['task_id']==row['task_id'] and task.get('public_tests',4)==row['public_tests'],
                    'Unbound visible inputs')
            monitor(row)
            d = root/slot['trial']
            d.mkdir()
            save(d/'slot.json',dict(slot=slot,policy=h))
            save(d/'plan.json',dict(inputs=row,profile=sha(bindings),budget=budget))
            def guard(body):
                require(sha(path)==h and sha(bindings)==policy['bindings'],'Policy or bundle changed')
                reserve(budget,meter(root,provider),body)
            try:
                episode.run(d,task,files,grader,provider,live(d,provider,guard))
                audit = episode.review(d,task,files,grader,provider,check)
                require(unchanged(config) and unchanged(policy) and audit['server_models']==[MODELS[provider]]
                        and (audit['reward'] in (0,1) or audit['category'] in ('agent_incomplete','invalid_submission')),
                        'Review provider identity, source or rating')
                save(d/'result.json',audit)
                projection = exchange.project(d,slot['trial'],task,provider,audit,starter=files[task['deliverable']])
                save(d/'projection.json',projection)
                if audit['submitted']:
                    saved=read(d/'reserved.json')
                    require(saved['source_sha256']==audit['source'],'Wrong reserved submission')
                    save(d/'evaluation.json',dict(trial=slot['trial'],receipt=sha(d/'reserved.json'),
                        source=audit['source'],category=saved['category'],reward=saved['reward']))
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
    # Conservative checkout-wide pinning of the executable domains. Material capsules
    # and role files have their own independent manifest checks.
    for folder in ('environment','scripts','task_families','verification_components','verifier'):
        sources.extend(Path(folder).rglob('*.py'))
        sources.extend(Path(folder).rglob('*.sv'))
    sources.append(Path('research/evaluation_inventory.py'))
    return {str(p):sha(p) for p in sorted(set(sources))}


def preflight(directory, bundle):
    """Resolve every declared branch without using inference or launching a grader."""
    entries,matrix = inventory(directory)
    configs = read(bundle)
    checked = adapters.qualify(configs)
    active = {r['task_id']:r for r in pool.catalog(compact=True)}
    results = {}
    for c,r in entries.items():
        if r.get('alias'):
            continue
        try:
            if r['kind']=='activity':
                require(active[r['task_id']].items()<=r.items(),'Unmatched activity')
            task,files,grader,replay = adapters.select(r,configs,checked)
            require(callable(replay) and callable(grader.grade) and task['task_id']==r['task_id']
                    and task.get('public_tests',4)==r['public_tests'] and sha(files['spec.md'])==r['spec']
                    and sha(files[task['deliverable']])==r['initial'],'Mismatched task binding')
        except (ValueError,RuntimeError,KeyError,OSError) as exc:
            results[c] = dict(status='hold',error=type(exc).__name__)
        else:
            results[c] = dict(status='bound',kind=r['kind'])
    return dict(index=sha(directory/'index.json'),bindings=sha(bundle),source_files=code(),
                scope='Local resolution only. No inference or independent grade.',results=results,
                matrix=len(matrix),counts=Counter(x['status'] for x in results.values()))


def resource_check(config,policy):
    """Read-only capacity check on the trusted grading host."""
    from environment.frozen_eda_job_v1 import Transport
    import shlex
    transport=Transport(config)
    require(sha(config)==policy['monitor_config'],'Wrong resource monitor')
    command="""import json,shutil
from pathlib import Path
busy=False
for p in Path('/proc').glob('[0-9]*/comm'):
    try:
        busy |= p.read_text().strip() in ('vcs','vcs1','simv','dc_shell','fm_shell','pt_shell')
    except FileNotFoundError:
        continue
memory=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))*1024
print(json.dumps([busy,memory,shutil.disk_usage('.').free]))
"""
    def check(row):
        busy,memory,disk=json.loads(transport.remote('python3 -c '+shlex.quote(command),timeout=30))
        # Uncached multi-scenario capsules can leave one build for each public and independent role.
        capsule = row.get('runner') in (adapters.COMPOSED,adapters.ROUTER) or row.get('kind')=='generated'
        reserve = max(policy['disk_reserve'], 320_000_000*(row['public_tests']+2) if capsule else 200_000_000)
        require(not busy and disk>=max(2**32,policy['min_disk'])+reserve
                and memory>=max(2**30,policy['min_memory']) and policy['disk_reserve']>0,'Insufficient headroom')
    return check


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('registry',type=Path)
    parser.add_argument('bundle',type=Path)
    commands=parser.add_subparsers(dest='command',required=True)
    check=commands.add_parser('check')
    check.add_argument('output',type=Path)
    run=commands.add_parser('run')
    for name in ('policy','root','monitor'):
        run.add_argument(name,type=Path)
    run.add_argument('provider',choices=MODELS)
    run.add_argument('--batch',type=int,required=True)
    args=parser.parse_args()
    if args.command=='check':
        outcome=preflight(args.registry,args.bundle)
        with args.output.open('x') as f:
            json.dump(outcome,f,indent=2)
        print(outcome['counts'])
    else:
        print(execute(args.policy,args.root,args.registry,args.bundle,args.provider,
                      resource_check(args.monitor,read(args.policy)),args.batch))
