"""Bind a constrained board-delay completion to DC, PT and the native tools."""
import json
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from .gate import HOME, PLAN, PROOF, SDK, HERE, ROOT, GOAL, Grader, replay, qualify, plan as design, read, require, sha

RUNNER = 'task_families.io_timing_v1.task'
TASK = BASE = 'two_channel_io_budget_v1'
START = '{"a":[80,300],"b":[160,370],"y":[],"z":[]}\n'


def material(create=False):
    z = read(PLAN)
    proof = read(PROOF)
    require(sha(PLAN)==proof['plan'] and all(sha(ROOT/n)==h for n,h in z['sources'].items())
            and z['window']==sha(HOME/'window.json') and z['probe']==sha(HOME/'timing-probe-plan.json'),
            'Stale timing evidence')
    qualify(z,proof['jobs'])
    meta = dict(task_id=TASK,base_task_id=BASE,condition='complete',goal=GOAL,deliverable='constraints.json',
                gate_sha256=sha(PROOF))
    root = ROOT/'tasks'/TASK
    files = {'task.json':json.dumps(meta,indent=2)+'\n','spec.md':(HERE/'spec.md').read_text(),
             'workspace/constraints.json':START}
    if create:
        (root/'workspace').mkdir(parents=True)
    for name,content in files.items():
        if create:
            with (root/name).open('xb') as file:
                file.write(content.encode())
        require((root/name).read_bytes()==content.encode(),'Stale workspace')
    deps = dict(z['sources'])
    for f in [PLAN,PROOF,HOME/'window.json',HOME/'timing-probe-plan.json',HERE/'task.py',HERE/'acceptance.py',
              *(root/n for n in files)]:
        deps[str(f.relative_to(ROOT))] = sha(f)
    return meta,files,deps,z


def eligible():
    meta,files,deps,z = material()
    summary = read(SDK)
    require(summary['task']==TASK and summary['gate']==sha(PROOF) and summary['source']==sha(HERE/'acceptance.py')
            and summary['terminal']['reward']==1 and summary['terminal']['evaluation_role']=='terminal'
            and [x['reward'] for x in summary['jobs']]==[None,0,1],'No native completion')
    deps[str(SDK.relative_to(ROOT))] = sha(SDK)
    return meta,files,deps,z


def bind(plan):
    meta,_,deps,z = eligible()
    trial, = plan['trials']
    require(plan['runtime']==RUNNER and trial['task_id']==TASK and plan['base_task_id']==BASE
            and plan['start_condition']==meta['condition'] and plan['goal']==GOAL and plan['feedback']=='category'
            and design(plan['config'])==z and deps.items()<=plan['source_files'].items()
            and run_v4.unchanged(plan),'Changed timing condition')
    return Grader(plan['config'])


def run(planfile,trial_id,out,sudo_password=None):
    g = bind(read(planfile))
    active = feedback.adapter(run_v4,None,g.goal,'category')
    active.graders = lambda key:(g.grade,lambda src,dest:g.grade(src,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)
