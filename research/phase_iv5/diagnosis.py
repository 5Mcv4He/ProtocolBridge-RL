"""One test-design representative for equivalent binary detection signatures."""
from dataclasses import asdict
from random import Random
from task_families.byte_walk import patterns
from .width import ROOT,v,require,fingerprint

GATE = ROOT/'pattern-controls.json'
CONTRACT = next(patterns.design.targets())


def describe(goal):
    gate = v.read(GATE)
    identity = v.api.digest(patterns.Grader.identity())
    require(gate['task']==CONTRACT.name and identity==gate['verifier'] and gate['cases']==120,
            'Wrong engineering object')
    for role in ('public','terminal','heldout'):
        require([r['reward'] for r in gate['controls'] if r['goal']==goal and r['role']==role]
                ==[0,1,None,None],'Missing controls')
    spec = patterns.spec(CONTRACT,goal)
    row = dict(task=CONTRACT.name,kind='byte_walk',origin=goal,spec=fingerprint(spec),
               initial=fingerprint('[]\n'),verifier=identity,bank=v.sha(GATE))
    return dict(row,condition=v.api.digest(row))


def panel(repeats=10):
    rng = Random(4624)
    for n in range(repeats):
        for goal in rng.sample(list(patterns.GOALS),len(patterns.GOALS)):
            yield dict(describe(goal),arm=goal,trial=f'patterns-{n}-{goal}',feedback='category',
                       limits=asdict(v.Limits(2,False,actions=10,requests=10)))


def materialize(slot,root,prefix=None):
    goal = slot['origin']
    require(slot in panel(),'Changed diagnostic condition')
    root.mkdir(exist_ok=True,parents=True)
    files = {}
    for name,text in [('spec.md',patterns.spec(CONTRACT,goal)),('tests.json','[]\n')]:
        f = root/name
        if not f.exists():
            f.write_bytes(text.encode())
        require(v.sha(f)==fingerprint(text),'Diagnostic input drift')
        files[name] = f
    return (dict(task_id=CONTRACT.name,deliverable='tests.json'),files,
            patterns.Grader(CONTRACT,goal,prefix),patterns.Grader.replay)
