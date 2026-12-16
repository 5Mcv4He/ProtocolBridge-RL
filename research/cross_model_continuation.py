"""Matched follow-up for two APB reduction starts and three FIFO stimulus repairs."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research import cross_model_trim_gate as trim, cross_model_fifo_gate as fifo
from research.cross_model_v1 import episode,exchange,transport,campaign as c
from research.cross_model_v1.episode import read,save,sha
from research.cross_model_v1.transport import MODELS,LIMITS,require
from research.bridge_phase.window import status

ORIGINS = (*trim.TRIALS,*fifo.SCHEDULE)
MODULES = {k:(trim if k in trim.TRIALS else fifo) for k in ORIGINS}


def location(home,module):
    return home/('fifo-gate' if module is fifo else 'trim-gate')


def prepare(home,parent,folder):
    bundle = read(home/'bundle.json')
    if MODULES[parent] is fifo:
        entries,_ = c.inventory(fifo.edit.HOME/'registry')
        grader = fifo.bind(parent,bundle,entries,folder)
        examples = fifo.cases(parent)
        replay = fifo.reduction.replay
    else:
        _,grader,examples = trim.cases(parent,bundle,folder)
        replay = trim.task.replay
    task = dict(task_id='continue_'+parent.replace('-','_'),deliverable='tests.json',public_tests=4)
    files = {f:folder/f for f in ('spec.md','tests.json')}
    require(examples['parent' if MODULES[parent] is fifo else 'long'][0]==files['tests.json'].read_bytes(),
            'Unbound starting trace')
    return task,files,grader,examples,replay


def rehearse(home,parent):
    """Replay confirmed industrial controls through both wire formats. No paid requests."""
    root = location(home,MODULES[parent])
    frozen = read(root/'plan.json')
    controls = read(root/'controls.json')
    jobs = frozen.get('jobs',frozen.get('checks'))
    require(controls['plan']==sha(root/'plan.json') and len(jobs)==len(controls['results']),
            'Missing gate checks')
    with TemporaryDirectory() as work:
        base = Path(work)
        task,files,grader,examples,replay = prepare(home,parent,base/'starter')
        lookup = {}
        for i,(job,record) in enumerate(zip(jobs,controls['results'])):
            require(job.items()<=record.items(),'Control order changed')
            if job.get('trial',job.get('parent'))!=parent:
                continue
            path = root/f'control-{i:02d}'/'run'
            result = replay(grader,path,job['role'],job['source'])
            require(sha(path/'result.json')==record['receipt'] and result['reward']==job['target']
                    and result['evaluation_role']==job['role'] and result['source_sha256']==job['source']
                    and (path/'candidate.json').read_bytes()==examples[job['label']][0],'Changed control')
            key = (job['role'],job['source'])
            require(key not in lookup,'Ambiguous replay')
            lookup[key] = result
        require(len(lookup)==2*len(examples),'Missing role')
        def recorded(path,dest,role):
            return lookup[role,sha(path)]
        bad = next(r for r,v in examples.values() if v is None)
        fixed, = [r for r,v in examples.values() if v==1]
        actions = [('read',dict(file=k)) for k in files]+[('test',{})]
        for variant in (bad,fixed):
            actions += [('edit',dict(file='tests.json',content=variant.decode())),('test',{})]
        actions.append(('submit',{}))
        for provider in MODELS:
            root = base/provider
            root.mkdir()
            session = episode.start(root,task,files,recorded)
            def scripted(i,body,timeout):
                name,a = actions[i-1]
                call = dict(id='gate-'+str(i),type='function',function=dict(name=name,arguments=json.dumps(a)))
                return dict(id='scripted-'+str(i),model=MODELS[provider],choices=[dict(finish_reason='tool_calls',
                            message=dict(role='assistant',content=None,tool_calls=[call]))])
            transport.solve(session,provider,scripted)
            public = [e['observation']['status'] for e in session.trace if
                      e['action']['tool']=='test' and e['observation_delivered']]
            require(public==['FAIL','INVALID','PASS'] and session.submitted
                    and session.finalize(True)['reward']==1 and
                    (session.out/'submission/tests.json').read_bytes()==fixed,'Native rehearsal failed')
        return dict(task=task,visible={k:sha(v) for k,v in files.items()},checks=len(lookup),
                    scripted_public=public,model_starts=0)


def schedule():
    for i,parent in enumerate(ORIGINS):
        for provider in list(MODELS)[::1 if i%2==0 else -1]:
            yield dict(parent=parent,provider=provider,trial=f'{provider}-continue-{i:02d}')


def plan(home):
    policy = home/'paired-policy.json'
    cfg = read(policy)
    require(c.code()==cfg['source_files'] and c.unchanged(cfg) and
            sha(home/'bundle.json')==cfg['bindings'],'Campaign drift')
    require(trim.plan(home/'bundle.json',policy)==read(location(home,trim)/'plan.json')
            and fifo.plan(home)==read(location(home,fifo)/'plan.json'),'Different gate plan')
    inputs = {p:rehearse(home,p) for p in ORIGINS}
    return dict(schema='repair-real-stimuli-v1',schedule=list(schedule()),policy=sha(policy),
                models=MODELS,limits=dict(LIMITS,tests=4),tasks=inputs,source=sha(__file__),
                gates={location(home,m).name:sha(location(home,m)/'controls.json') for m in (fifo,trim)},
                question='Can either service preserve fault coverage under deletions or repair an actual failing FIFO probe within a cell budget?',
                design='Exploratory, one session per service per parent. No outcome-based replacement.',
                metrics=['scope violations','first execution','changed re-test','submission','reward','tokens','elapsed'],
                exclusion='Do not use secondary evaluation for sampling. Compare matched parents only.',
                max_micro_cny_per_provider=2350000,reported_tokens_stop_per_provider=175000)


def run(home,monitor,global_usage):
    directory = home/'continuation'
    scope = directory/'plan.json'
    policy = home/'paired-policy.json'
    cfg = read(policy)
    capacity = c.resource_check(monitor,cfg)
    with c.exclusive(home/'primary'),c.exclusive(directory):
        spec = read(scope)
        anchor = sha(scope)
        require(spec==plan(home) and cfg==read(home/'primary/policy.json') and cfg['mode']=='paired'
                and Path(cfg['root']).resolve()==(home/'primary').resolve(),'Plan mismatch')
        for provider in MODELS:
            c.endpoint(provider)
        for slot in schedule():
            if status(directory,slot,anchor)=='sealed':
                continue
            parent,provider = slot['parent'],slot['provider']
            limits = cfg['providers'][provider]
            def guard(body):
                require(sha(scope)==anchor and sha(policy)==spec['policy'] and sha(__file__)==spec['source']
                        and c.code()==cfg['source_files'] and c.unchanged(cfg) and sha(home/'bundle.json')==cfg['bindings']
                        and all(sha(home/k/'controls.json')==v for k,v in spec['gates'].items()),'Changed scope')
                local = c.meter(directory,provider)
                total = global_usage(provider)
                require(local['starts']<=total['starts']<=limits['max_starts'] and total['tokens']>=local['tokens'],
                        'Unreconciled campaign')
                c.reserve(limits,total,body)
                c.reserve(dict(limits,max_micro_cny=spec['max_micro_cny_per_provider'],
                               reported_tokens_stop=spec['reported_tokens_stop_per_provider']),local,body)
            require(global_usage(provider)['starts']<limits['max_starts'],'Start cap')
            guard(dict(max_tokens=LIMITS['output_per_response']))
            capacity(dict(kind='activity',public_tests=4))
            folder = directory/slot['trial']
            folder.mkdir()
            save(folder/'slot.json',dict(scope=anchor,slot=slot))
            task,files,grader,_,audit = prepare(home,parent,folder/'starter')
            material = spec['tasks'][parent]
            require(task==material['task'] and material['visible']=={k:sha(v) for k,v in files.items()},
                    'Changed materials')
            save(folder/'plan.json',dict(scope=anchor,material=material))
            episode.run(folder,task,files,grader,provider,c.live(folder,provider,guard))
            result = episode.review(folder,task,files,grader,provider,audit)
            require(result['server_models']==[MODELS[provider]] and (result['reward'] in (0,1)
                    or result['category'] in ('invalid_submission','agent_incomplete')),'Review episode')
            save(folder/'result.json',result)
            projection = exchange.project(folder,slot['trial'],task,provider,result,starter=files['tests.json'])
            exchange.replay(projection)
            save(folder/'projection.json',projection)
            if result['submitted']:
                held = read(folder/'reserved.json')
                require(held['source_sha256']==result['source'],'Different evaluation file')
                save(folder/'evaluation.json',dict(trial=slot['trial'],source=result['source'],
                     receipt=sha(folder/'reserved.json'),reward=held['reward'],category=held['category']))
            save(folder/'completion.json',dict(result_sha256=sha(folder/'result.json'),evidence_files=c.evidence_files(folder)))
            print(slot['trial'],result['category'],result['reported_tokens'],flush=True)
