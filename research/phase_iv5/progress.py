"""Paired feedback on the public test only. The numeric arm never gives test vectors."""
from pathlib import Path
from random import Random
from . import diagnosis, faults
from .matched import require,v
from task_families.byte_walk import patterns


def distinguish(rows):
    return len(set(zip(*rows,strict=True)) | {(0,)*len(rows)})


def information(slot,text):
    """Use only the public file, public design and explicitly named objectives."""
    goal = slot['origin']
    if slot['kind']=='byte_walk':
        rows = patterns.parse(text,goal)
        require(rows is not None and goal=='minimum','Unbound bridge probe')
        return dict(distinct_devices=distinguish([patterns.analytic(c) for c in rows]),required=6)
    p = faults.a.inventory()[slot['task']]
    rows = faults.decode(p,goal,text)
    require(rows and goal in ('predict','compact','joint'),'Unbound gate probe')
    _,wrong,mask = faults.a.check.evaluate(p,rows)
    details = {}
    if goal!='compact':
        details.update(incorrect_words=wrong)
    if goal!='predict':
        details.update(faults_detected=mask.bit_count(),faults_required=len(p.sites))
    return details


def attach(session,slot):
    from research.phase_iii import observe
    observe.attach(session,slot)
    if slot['policy']=='class':
        return
    require(slot['policy']=='counts' and slot['adapter']==v.sha(Path(__file__)),'Wrong arm')
    base = session.handle

    def handle(action):
        result = base(action)
        if action.get('tool')=='test' and result.get('status')=='FAIL':
            path = session.work/session.filename
            require(result['source_sha256']==v.sha(path),'Stale public input')
            result['objective_counts'] = information(slot,path.read_text())
            v.save(session.out/'trace.json',session.trace)
        return result
    session.handle = handle


def adapters():
    """Isolated imports keep the original study and its global bindings intact."""
    from research.phase_iii import observe,exchange
    from importlib.util import module_from_spec,spec_from_file_location

    def with_feedback(module):
        spec = spec_from_file_location(module.__name__+'_counts',module.__file__)
        copy = module_from_spec(spec)
        spec.loader.exec_module(copy)
        copy.attach = attach
        return copy
    return with_feedback(observe),with_feedback(exchange)


def panel():
    rng = Random(4521)
    trials = [s for s in faults.panel(1) if s['origin']!='cover']
    bus = [s for s in diagnosis.panel() if s['origin']=='minimum']
    for i in range(5):
        for original in rng.sample(trials+bus[2*i:2*i+2],len(trials)+2):
            for policy in rng.sample(['class','counts'],2):
                trial = f"progress-{i}-{original['trial']}-{policy}"
                yield dict(original,trial=trial,policy=policy,baseline=original['trial'],
                           adapter=v.sha(Path(__file__)))


def materialize(slot,root,prefix=None):
    original = dict(slot)
    policy = original.pop('policy')
    original['trial'] = original.pop('baseline')
    require(original.pop('adapter')==v.sha(Path(__file__)) and policy in ('counts','class'),
            'Changed feedback')
    bus = slot['kind']=='byte_walk'
    producer = diagnosis if bus else faults
    return producer.materialize(original,root,prefix)
