"""Separate providing timing equations from localizing errors in public tests."""
from dataclasses import asdict
from pathlib import Path
from functools import lru_cache
from random import Random
from . import timing,progress
from .matched import require,v,fingerprint

GUIDE = """
Derivation aid. For each mode separately substitute the numbers in the
following formulae. Use signed arithmetic including signed clock offsets.
a,b: min = early + first + wire_min; max = late + second + wire_max.
y,z: min = wire_min - late - first; max = wire_max + second - early.
Across the modes use the smallest min and largest max for each port.
"""
POLICIES = ('class','labels','rules','both')


def panel():
    rng = Random(4561)
    base = [s for s in timing.catalog() if s['origin'] in ('hold','blank')]
    targets = {p.name:p for p in timing.design.targets()}
    for i in range(5):
        for s in rng.sample(base,len(base)):
            for policy in rng.sample(POLICIES,4):
                slot = dict(s)
                if policy in ('rules','both'):
                    slot['spec'] = fingerprint(targets[s['task']].spec()+GUIDE)
                    slot['condition'] = v.api.digest([s['condition'],slot['spec']])
                yield dict(slot,trial=f"guide-{i}-{s['task']}-{s['origin']}-{policy}",
                           policy=policy,adapter=v.sha(Path(__file__)),block=s['condition'],
                           feedback='category',arm=policy,
                           limits=asdict(v.Limits(2,False,actions=10,requests=10)))


@lru_cache(maxsize=1)
def _index(keys):
    # Only cache the checked public schedule. No candidate or grade is cached.
    return {s['trial']:s for s in panel()}


def materialize(slot,root,prefix=None):
    files = (Path(__file__),Path(timing.__file__),timing.GATE,timing.MEASUREMENTS)
    keys = tuple(v.sha(p) for p in files)+(v.api.digest(timing.check.identity()),)
    require(_index(keys).get(slot['trial'])==slot,'Unscheduled guide')
    p, = [p for p in timing.design.targets() if p.name==slot['task']]
    spec = p.spec()+(GUIDE if slot['policy'] in ('rules','both') else '')
    root.mkdir(exist_ok=True,parents=True)
    files = {}
    for name,k,raw in [('spec.md','spec',spec),('constraints.json','initial',p.start(slot['origin']))]:
        path = root/name
        if not path.exists():
            path.write_bytes(raw.encode())
        require(v.sha(path)==slot[k]==fingerprint(raw),'Changed constraint start')
        files[name] = path
    judge = timing.check.Grader(p)
    require(v.api.digest(judge.files)==slot['verifier'],'Judge drift')
    return dict(task_id=p.name,deliverable='constraints.json'),files,judge,judge.replay


def labels(p,text):
    values = timing.check.jobs.parse(text.encode())
    margins = timing.check.margins(p,values,'public')
    return [pin+'.'+edge for pin,row in margins.items()
            for edge,value in zip(('min','max'),row,strict=True) if value]


def attach(session,slot):
    from research.phase_iii import observe
    observe.attach(session,slot)
    require(slot['policy'] in POLICIES,'Unknown timing contrast')
    if slot['policy'] in ('class','rules'):
        return
    base = session.handle
    p, = [p for p in timing.design.targets() if p.name==slot['task']]

    def handle(action):
        z = base(action)
        if action.get('tool')=='test' and z.get('status')=='FAIL':
            path = session.work/session.filename
            require(z['source_sha256']==v.sha(path),'Stale public constraint')
            z['nontight_or_unsafe_bounds'] = labels(p,path.read_text())
            require(z['nontight_or_unsafe_bounds'],'Unexplained rejection')
            v.save(session.out/'trace.json',session.trace)
        return z
    session.handle = handle


def adapters():
    live,replay = progress.adapters()
    live.attach = replay.attach = attach
    return live,replay
