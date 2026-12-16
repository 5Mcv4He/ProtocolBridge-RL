"""Paired retest of the six historical checker repairs under direct provider calls.

The previous DSH histories remain separate. Reconstruct both visible files and
the original negative witness, then require new industrial controls before use.
"""
import json
from pathlib import Path

from research import cross_model_restoration as old, cross_model_recovery as prior
from research.bridge_phase.window import status
from research.cross_model_v1 import bindings, campaign as c, episode, exchange
from research.cross_model_v1.episode import read, save, sha
from research.cross_model_v1.transport import MODELS, LIMITS, require

NAME = 'checker-retest'
RUNTIME = 'environment.native_tools.repair_views_v2'
TOOLS = (__file__,old.__file__,prior.__file__,bindings.__file__)


def select():
    inventory = read(old.OUTPUT)
    require(inventory==old.summarize(inventory['rows']), 'Historical index changed')
    rows = [r for r in inventory['rows'] if r['condition']['runtime']==RUNTIME
            and r['condition']['file']=='checker.sv']
    require(len(rows)==len({r['condition']['task'] for r in rows})==6,'Unexpected checker conditions')
    return rows


def material(record):
    condition = record['condition']
    task = condition['task']
    file = condition['file']
    folder = Path('tasks')/task
    meta = read(folder/'task.json')
    require(meta['base_task_id']==condition['base'] and meta['witness']=='transition_mismatch'
            and meta['initial_sha256']==condition['initial'] and meta['condition']=='repair-view-v2',
            'Wrong source')
    require([condition[k] for k in ('actions','requests','tests','output')]==
            [LIMITS[k] for k in ('actions','requests','tests','output_per_response')],'Different budgets')
    files = {'spec.md':folder/'spec.md',file:folder/'workspace'/file}
    require(sha(files['spec.md'])==condition['spec'] and sha(files[file])==condition['initial'],
            'Starter mismatch')
    task = dict(task_id=task,deliverable=file,profile='finite',public_tests=condition['tests'])
    base, = [e for e in old.lines(old.REGISTRY/'entries.jsonl') if e['task_id']==condition['base']]
    require(base['kind']=='finite' and meta['base_qualification_sha256']==base['gate']
            and meta['base_spec_sha256']==base['spec'], 'Different parent contract')
    _, _, grader, _ = bindings.finite_binding(base)
    return task, files, grader


def design(policy):
    records = select()
    schedule = []
    controls = {}
    for i,r in enumerate(records):
        task, _, g = material(r)
        base = Path('tasks')/g.key
        controls[task['task_id']] = dict(negative=r['condition']['initial'],parent=sha(base/'task.json'),
                                         gate=read(Path('tasks')/task['task_id']/'task.json')['base_qualification_sha256'],
                                         positive=sha(base/'reference.sv'),alternate=sha(base/'alternate.sv'))
        for model in list(MODELS)[::-1 if i%2 else 1]:
            schedule.append(dict(trial=f'{model}-checker-{i}',provider=model,index=i))
    return dict(schema='historical-checker-retest-v1',policy=sha(policy),inventory=sha(old.OUTPUT),
                records=records,controls=controls,schedule=schedule,models=MODELS,limits=LIMITS,
                sources={Path(f).name:sha(f) for f in TOOLS},
                question='Can the two services repair false positives or missed violations on the original starter?',
                grouping='One pair per original checker repair. Group on parent. A new transport, not a DSH replication.',
                outcomes=['first test','retested failure','submission','binary reward','tokens','elapsed seconds'],
                max_micro_cny_per_provider=4500000,reported_tokens_stop_per_provider=225000,
                max_control_grades=24,max_model_grades=72,
                stop='No replacement. Stop on unsealed activity, drift, unknown verdict or a local or shared limit.')


def fixtures(work, record, provider, execute):
    task, files, g = material(record)
    base = Path('tasks')/g.key
    file = task['deliverable']
    calls = [('read',dict(file='spec.md')),('read',dict(file=file)),('test',{}),
             ('edit',dict(file=file,content=(base/'alternate.sv').read_text())),('test',{}),
             ('edit',dict(file=file,content=(base/'reference.sv').read_text())),('submit',{})]

    def send(i,request,timeout):
        name,args = calls[i-1]
        call = dict(id=f'f-{i}',type='function',function=dict(name=name,arguments=json.dumps(args)))
        response = dict(id=f'f-{i}',model='fixture',choices=[dict(finish_reason='tool_calls',
                        message=dict(role='assistant',content=None,tool_calls=[call]))],
                        usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2))
        save(work/f'api-{i:02d}.json',dict(request=request,response=response))
        return response

    if execute:
        work.mkdir()
        episode.run(work,task,files,g,provider,send)
    result = episode.review(work,task,files,g,provider,bindings.Finite.replay)
    require(result['reward']==1 and result['submitted'] and result['tests']==2,'Bad fixture')
    checks = []
    for name, source, phase, expected in (
            ('session/public-03',files[file],'public',0), ('session/public-05',base/'alternate.sv','public',1),
            ('session/terminal',base/'reference.sv','terminal',1), ('reserved',base/'reference.sv','heldout',1)):
        x = g.replay(work/name,phase,sha(source))
        require(x['reward']==expected and x['compile_exit']==x['simulation_exit']==0 and
                x['category']==('pass' if expected else 'transition_mismatch'),'Wrong control')
        checks.append(dict(receipt=sha(work/name/'result.json'),phase=phase,**exchange.receipt(x)))
    return dict(task=task['task_id'],base=g.key,provider=provider,model_starts=0,checks=checks)


def qualify(home, monitor, originals, execute=False):
    policy = home/'paired-policy.json'
    spec = design(policy)
    cap = c.resource_check(monitor,read(policy))
    root = home/'checker-controls'
    if execute:
        root.mkdir(exist_ok=True)
        if not (root/'design.json').exists():
            save(root/'design.json',spec)
    require(read(root/'design.json')==spec,'Different control plan')
    records = []
    for i,r in enumerate(spec['records']):
        original = old.targets()[r['plan']]
        plan, _, base, file = old.validate(Path(originals[r['plan']]),original)
        require(old.project(original,plan,base,file)==r,'Different validated plan')
        path = root/r['condition']['task']
        start = execute and not path.exists()
        if start:
            cap(dict(kind='finite',public_tests=4))
        entry = fixtures(path,r,spec['schedule'][2*i]['provider'],start)
        seal = path/'review.json'
        if start:
            save(seal,entry)
        require(read(seal)==entry,'Different check')
        records.append(entry)
        if start:
            print(entry['task'],len(entry['checks']),flush=True)
    return dict(spec,industrial=records)


def used(home, provider):
    total = prior.used(home,provider)
    total.update(c.meter(home/NAME,provider))
    return total


def execute(home, monitor, originals):
    root = home/NAME
    policy = home/'paired-policy.json'
    cfg = read(policy)
    capacity = c.resource_check(monitor,cfg)
    with c.exclusive(home/'primary'):
        require(read(home/'primary/policy.json')==cfg and cfg['mode']=='paired' and
                Path(cfg['root']).resolve()==(home/'primary').resolve() and
                sha(home/'bundle.json')==cfg['bindings'] and cfg['source_files']==c.code() and
                c.unchanged(cfg),'Changed main campaign')
        for key in MODELS:
            c.endpoint(key)
        spec = qualify(home,monitor,originals,execute=True)
        root.mkdir(exist_ok=True)
        plan = root/'plan.json'
        if not plan.exists():
            save(plan,spec)
        require(spec==read(plan),'Historical plan drift')
        anchor = sha(plan)
        for slot in spec['schedule']:
            if status(root,slot,anchor)=='sealed':
                continue
            provider = slot['provider']
            budget = cfg['providers'][provider]
            record = spec['records'][slot['index']]
            task, files, g = material(record)

            def guard(body):
                require(sha(plan)==anchor and sha(policy)==spec['policy'] and cfg['source_files']==c.code()
                        and c.unchanged(cfg) and all(sha(p)==spec['sources'][Path(p).name] for p in TOOLS)
                        and sha(old.OUTPUT)==spec['inventory'],'Changed historical runner')
                total = used(home,provider)
                require(total['starts']<=budget['max_starts'],'Too many starts')
                c.reserve(budget,total,body)
                c.reserve(dict(budget,max_micro_cny=spec['max_micro_cny_per_provider'],
                               reported_tokens_stop=spec['reported_tokens_stop_per_provider']),
                          c.meter(root,provider),body)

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
