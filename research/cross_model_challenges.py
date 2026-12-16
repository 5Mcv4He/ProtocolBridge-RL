"""Qualification and bounded live entry for second-generation validation activities."""
from pathlib import Path
from tempfile import TemporaryDirectory
from research import cross_model_witness as witness, cross_model_witness_session as witness_session
from research import cross_model_word_tests as word, cross_model_word_session as word_session
from research import cross_model_word as pins
from research import cross_model_pin_checker as pin, cross_model_pin_session as session
from research.cross_model_v1 import campaign as c, episode, exchange
from research.cross_model_v1.episode import read,sha,save
from research.cross_model_v1.transport import MODELS,LIMITS,require
from research.bridge_phase.window import status

ROOT=witness.ROOT


def admission(compiler,runtime):
    require(witness_session.qualify()==read(ROOT/'witness-controls.json'),'Different reachable monitor pair')
    require(word_session.acceptance(compiler,runtime)==read(ROOT/'word-native.json'),'Different simulator checks')
    require(session.qualify(compiler,runtime)==read(ROOT/'pin-native.json'),'Different RFFE controls')
    return {name:sha(ROOT/name) for name in ('word-controls.json','word-native.json',
                                            'word-probes.json','witness-controls.json',
                                            'pin-controls.json','pin-native.json','rffe-pins.json')}


def plan(policy,compiler,runtime):
    # Header of the independent tranche. Only executable paths supplied by the trusted caller.
    controls=admission(compiler,runtime)
    files={p.name:sha(p) for p in map(Path,(__file__,witness.__file__,witness_session.__file__,
            word.__file__,word_session.__file__,pins.__file__,pins.BENCH,pin.__file__,
            session.__file__,pin.BENCH,pin.BENCH.with_suffix('.py')))}
    with TemporaryDirectory() as temp:
        tasks={'witness':witness.produce(Path(temp)/'checker'),'word':word.material(Path(temp)/'word'),
               'rffe':pin.material(Path(temp)/'rffe')}
    schedule=[]
    for j,arm in enumerate(tasks):
        for provider in list(MODELS)[::1 if j==0 else -1]:
            schedule.append(dict(arm=arm,provider=provider,trial=provider+'-isolate-'+arm))
    return dict(schema='adaptive-validation-v2',policy=sha(policy),controls=controls,sources=files,
                tools=dict(compiler=sha(compiler[0]),runtime=sha(runtime[0])),tasks=tasks,schedule=schedule,
                models=MODELS,limits=dict(LIMITS,tests=3),
                question='Can both services diagnose two directions of a checker error, distinguish write faults and repair a four-state RFFE monitor?',
                metrics=['invalid tests','first public outcome','verified repair','submitted','reward','tokens','time'],
                design='One independent attempt per service and activity. No replacement or retry.',
                stop='Stop on a receipt gap, changed evidence, infrastructure error, or either applicable limit.',
                exclusions='Local bounded tasks only. No claim of full bridge repair, industrial admission or novel defect transfer.',
                max_micro_cny_per_provider=2200000,reported_tokens_stop_per_provider=155000)


def bind(slot,folder,compiler,runtime):
    if slot['arm']=='witness':
        return witness.produce(folder),witness.Grader(),witness_session.replay
    if slot['arm']=='rffe':
        return pin.material(folder),pin.Grader(compiler,runtime),session.replay
    require(slot['arm']=='word','Unsupported arm')
    return word.material(folder),word.Grader(compiler,runtime),word_session.replay


def execute(home,directory,compiler,runtime,global_usage):
    """Operator supplies the campaign-wide accounting function, including all prior windows."""
    primary=home/'primary'
    policy=home/'paired-policy.json'
    cfg=read(policy)
    scope=directory/'plan.json'
    spec=read(scope)
    anchor=sha(scope)
    with c.exclusive(primary), c.exclusive(directory):
        require(spec==plan(policy,compiler,runtime) and cfg==read(primary/'policy.json')
                and Path(cfg['root']).resolve()==primary.resolve() and cfg['mode']=='paired'
                and cfg['source_files']==c.code() and c.unchanged(cfg),'Campaign or plan drift')
        for provider in MODELS:
            c.endpoint(provider)
        for slot in spec['schedule']:
            if status(directory,slot,anchor)=='sealed':
                continue
            provider=slot['provider']
            limits=cfg['providers'][provider]
            def guard(body):
                require(sha(scope)==anchor and sha(policy)==spec['policy'] and c.unchanged(cfg)
                        and all(sha(ROOT/n)==h for n,h in spec['controls'].items())
                        and all(sha(Path(__file__).parent/n)==h for n,h in spec['sources'].items())
                        and sha(compiler[0])==spec['tools']['compiler'] and sha(runtime[0])==spec['tools']['runtime'],
                        'Changed qualification')
                used=global_usage(provider)
                local=c.meter(directory,provider)
                require(used['starts']<=limits['max_starts'] and used['tokens']>=local['tokens']
                        and used['starts']>=local['starts'],'Incomplete accounting')
                c.reserve(limits,used,body)
                c.reserve(dict(limits,max_micro_cny=spec['max_micro_cny_per_provider'],
                          reported_tokens_stop=spec['reported_tokens_stop_per_provider']),local,body)
            require(global_usage(provider)['starts']<limits['max_starts'],'No start capacity')
            guard(dict(max_tokens=LIMITS['output_per_response']))
            d=directory/slot['trial']
            d.mkdir()
            save(d/'slot.json',dict(scope=anchor,slot=slot))
            material,grader,audit=bind(slot,d/'starter',compiler,runtime)
            require(material==spec['tasks'][slot['arm']],'Changed witness')
            task=material['task']
            files={name:d/'starter'/name for name in ('spec.md',task['deliverable'])}
            save(d/'plan.json',dict(scope=anchor,material=material))
            episode.run(d,task,files,grader,provider,c.live(d,provider,guard))
            result=episode.review(d,task,files,grader,provider,audit)
            require(result['server_models']==[MODELS[provider]] and (result['reward'] in (0,1)
                    or result['category'] in ('invalid_submission','agent_incomplete')),'Review episode')
            save(d/'result.json',result)
            projection=exchange.project(d,slot['trial'],task,provider,result,starter=files[task['deliverable']])
            exchange.replay(projection)
            save(d/'projection.json',projection)
            if result['submitted']:
                held=read(d/'reserved.json')
                require(held['source_sha256']==result['source'],'Different evaluation file')
                save(d/'evaluation.json',dict(trial=slot['trial'],source=result['source'],
                     receipt=sha(d/'reserved.json'),reward=held['reward'],category=held['category']))
            save(d/'completion.json',dict(result_sha256=sha(d/'result.json'),evidence_files=c.evidence_files(d)))
            print(slot['trial'],result['category'],result['reported_tokens'],flush=True)
