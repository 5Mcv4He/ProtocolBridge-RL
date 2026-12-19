"""Isolate response calculation, pin coverage and compaction on the same gate cones."""
from dataclasses import asdict
import json
from pathlib import Path
from random import Random
import re
import tempfile

from research.phase_iv import atpg_suite as a
from .matched import v, require, fingerprint

GOALS = ('predict','cover','compact','joint')
GATE = Path('experiments/phase-iv5/fault-controls.json')


def fixed(p):
    rng = Random(19019)
    return rng.sample(sorted(a.c.masks(p)),len(a.c.optimum(p)))


def spec(p, goal):
    if goal=='joint':
        return a.spec(p)
    if goal=='predict':
        return f"""Simulate this {p.role} for a tester.
{p.netlist()}
Inputs from left to right: {' '.join(p.pins)}
Outputs from left to right: {' '.join(p.outputs)}
For each of the following input words, in order, predict the fault-free
output word. This is combinational. No state. Replace patterns.json with
a JSON array of exactly {len(fixed(p))} binary strings of length {len(p.outputs)}.
No input digits or separators inside those strings. Submit explicitly.
Stimuli: {' '.join(fixed(p))}
"""
    limit = len(a.c.optimum(p)) if goal=='compact' else 2*len(a.c.optimum(p))
    return f"""Generate manufacturing stimuli for a {p.role}.
{p.netlist()}
Deliver patterns.json as a JSON array of 1 to {limit} strings. Each string
contains {len(p.pins)} binary digits in this input order: {' '.join(p.pins)}.
Provide only input bits. The tester computes expected outputs itself.
Detect all {len(p.sites)} single stuck faults on primary pins. Force one
input (before fanout) or one output permanently to 0 or 1 at a time.
Each such fault must change at least one output for at least one input
word. No internal faults. Combinational. Duplicates consume capacity.
Submit explicitly.
"""


def decode(p, goal, text):
    if goal=='joint':
        return a.check.parse(p,text)
    try:
        words = json.loads(text)
    except (ValueError,RecursionError):
        return None
    predict = goal=='predict'
    n = len(p.outputs if predict else p.pins)
    if (not text.isascii() or len(text)>4096 or not isinstance(words,list) or not 1<=len(words)<=64
            or any(type(x)!=str or not re.fullmatch(f'[01]{{{n}}}',x) for x in words)):
        return None
    if predict:
        if len(words)!=len(fixed(p)):
            return None
        return list(zip(fixed(p),words,strict=True))
    return [(x,p.read(x)) for x in words]


class Grader(a.check.Grader):
    def __init__(self,p,goal,prefix=None):
        super().__init__(p,prefix)
        self.goal = goal
        self.files = identity()

    def evaluate(self,path,role):
        p = self.c
        require(self.files==identity() and role in ('public','terminal','heldout'),'Gate drift')
        rows = decode(p,self.goal,path.read_text())
        base = dict(task_id=p.name,evaluation_role=role,source_sha256=v.sha(path),
                    method='fault-steps-1',goal=self.goal,verifier=self.files)
        if not rows:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        what,wrong,hits = a.check.evaluate(p,rows)
        if self.goal=='predict' and not wrong:
            what = 'pass'
        if self.goal=='cover' and hits==a.c.full(p) and len(rows)<=2*len(a.c.optimum(p)):
            what = 'pass'
        obs = a.check.challenge.simulate(self.prefix,a.check.bench(p,rows,role),a.check.module(p))
        require(obs['status']=='pass' and obs['observations']==len(rows),'Unconfirmed fault bank')
        return dict(base,reward=int(what=='pass'),category=what,verification_complete=True,
                    observation=obs,failed_patterns=wrong,detected=hits,total=a.c.full(p))


def identity():
    return {**a.check.identity(),'research/phase_iv5/faults.py':v.sha(Path(__file__))}


def examples(p,goal):
    if goal=='joint':
        return [a.check.encode(p,k) for k in ('good','reverse','expected','omit','long','blank')]
    if goal=='predict':
        rows = [p.read(x) for x in fixed(p)]
        return [json.dumps(rows),json.dumps([str(1-int(rows[0][0]))+rows[0][1:]]+rows[1:]),'[]']
    good = list(a.c.optimum(p))
    return list(map(json.dumps,[good,good[::-1],good[:-1],good*2,[]]))


def controls(prefix):
    for p in a.inventory().values():
        for goal in GOALS:
            g = Grader(p,goal,prefix)
            for i,text in enumerate(examples(p,goal)):
                expected = dict(predict=[1,0,None],joint=[1,1,0,0,0,None],
                                compact=[1,1,0,0,None],cover=[1,1,0,1,None])[goal][i]
                with tempfile.TemporaryDirectory() as tmp:
                    f = Path(tmp)/'patterns.json'
                    f.write_text(text)
                    for role in ('public','terminal','heldout'):
                        record = g.grade(f,f.parent/role,role)
                        require(record['reward']==expected,'Wrong control judgment')
                        yield dict(task=p.name,goal=goal,source=v.sha(f),role=role,index=i,
                                   reward=expected,category=record['category'],
                                   verifier=v.api.digest(g.files),spec=fingerprint(spec(p,goal)),
                                   observation=record.get('observation'))


def describe(p,goal):
    info = dict(task=p.name,origin=goal,kind='pin_atpg',spec=fingerprint(spec(p,goal)),
                initial=fingerprint(''),verifier=v.api.digest(identity()))
    rows = [r for r in v.read(GATE) if r['task']==p.name and r['goal']==goal]
    require(all(r['verifier']==info['verifier'] and r['spec']==info['spec'] for r in rows)
            and all({r['reward'] for r in rows if r['role']==role}=={0,1,None}
                    for role in ('public','terminal','heldout')),'Missing fault controls')
    return dict(info,bank=v.sha(GATE),condition=v.api.digest(info))


def panel(repeats=5):
    rng = Random(455)
    blocks = {p.name:[describe(p,k) for k in GOALS] for p in a.inventory().values()}
    for i in range(repeats):
        for task in rng.sample(sorted(blocks),len(blocks)):
            for row in rng.sample(blocks[task],len(GOALS)):
                yield dict(row,trial=f"cones-{i}-{task}-{row['origin']}",arm=row['origin'],
                           limits=asdict(v.Limits(2,False,actions=10,requests=10)),feedback='category')


def materialize(slot,root,prefix=None):
    p = a.inventory()[slot['task']]
    k = slot['origin']
    require(describe(p,k).items()<=slot.items() and slot['feedback']=='category','Wrong start')
    root.mkdir(parents=True,exist_ok=True)
    files = {}
    for name,text in [('spec.md',spec(p,k)),('patterns.json','')]:
        f = root/name
        if not f.exists():
            f.write_bytes(text.encode())
        require(v.sha(f)==fingerprint(text),'Changed fault task')
        files[name] = f
    return dict(task_id=p.name,deliverable='patterns.json'),files,Grader(p,k,prefix),Grader.replay
