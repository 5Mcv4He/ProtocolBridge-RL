"""One-file SWD assertion repair with a fresh terminal run after submission."""
import json
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from .gate import START, PLAN, PROOF, qualify
from .property import Grader, GOAL, HOME, ROOT, read, replay, require, sha

RUNNER = 'task_families.swd_turnaround_v1.task'
SDK = HOME/'swd-sdk.json'
TASK = 'swd_turnaround_repair_v1'


def material(create=False):
    qualify(read(PROOF))
    z = read(PLAN)
    meta = dict(task_id=TASK,base_task_id='swd_read_v1',condition='repair_return_gap',
                goal=GOAL,deliverable='property.sv',gate_sha256=sha(PROOF))
    files = {'workspace/property.sv':START.decode(),'task.json':json.dumps(meta,indent=2)+'\n',
             'spec.md':"""# Check both SWD read turnarounds

The target and host share a wire. The target must release it for the
turnaround sample after the host parks the request and again after the
target sends parity. The starter assertion covers only the first gap.

Repair only `property.sv`. Every non-reset rising edge with `park` (request
Park) or `last` (final parity bit) starts a check. The markers never overlap.
Exactly one rising edge later the target output enable `oe` must be zero.
Do not enforce its value on the marker itself or on unrelated samples.
The resolved wire level `line_bit` can vary independently of ownership.
Reset cancels pending checks. The harness supplies clock and reset gating.

Submit one ASCII SVA implication body up to 200 bytes. Use `|->` or `|=>`
with an optional final semicolon. Each side is one atom or two atoms
joined by `&&`, `||`, `==` or `!=`, optionally enclosed in parentheses.
An atom is one of the four named inputs, `1'b0` or `1'b1`, optionally
negated with `!`. The inputs are single bits.

Both trigger ticks and failure ticks must match exactly on legal reads,
injected direction errors and reset or signal independence checks.
Public tests return a category. Call submit to freeze the file for fresh
terminal evaluation. A third partition is evaluated separately.
"""}
    deps = dict(z['sources'])
    for path in (PROOF,PLAN):
        deps[str(path.relative_to(ROOT))] = sha(path)
    for n,text in files.items():
        path = ROOT/'tasks'/TASK/n
        if create:
            path.parent.mkdir(exist_ok=True,parents=True)
            with path.open('xb') as stream:
                stream.write(text.encode())
        require(path.read_bytes()==text.encode(),'Changed material')
        deps[str(path.relative_to(ROOT))] = sha(path)
    return meta,files,deps,z


def eligible():
    from .acceptance import validate
    meta,_,deps,_ = material()
    validate(read(SDK))
    deps[str(SDK.relative_to(ROOT))] = sha(SDK)
    return meta,deps


def bind(plan):
    trial, = plan['trials']
    meta,_,deps,z = material()
    require(plan['runtime']==RUNNER and trial['task_id']==TASK and plan['feedback']=='category'
            and plan['start_condition']==meta['condition'] and plan['base_task_id']==meta['base_task_id']
            and plan['goal']==GOAL and sha(plan['config'])==z['config']
            and sha(plan['selector_file'])==z['selector'] and deps.items()<=plan['source_files'].items()
            and run_v4.unchanged(plan),'Changed qualification')
    return Grader(plan['config'],Path(plan['capture_root']),Path(plan['selector_file']))


def run(planfile,trial_id,out,sudo_password=None):
    plan = read(planfile)
    require(eligible()[1].items()<=plan['source_files'].items(),'Missing worker evidence')
    g = bind(plan)
    active = feedback.adapter(run_v4,None,g.goal,'category')
    active.graders = lambda key:(g.grade,lambda src,dest:g.grade(src,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)
