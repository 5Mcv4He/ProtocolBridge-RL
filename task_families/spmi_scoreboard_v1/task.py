"""Bind a bounded missing scoreboard to source-checked capture and grading evidence."""
import json
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from task_families.diagnostics_v3.pool import HOME, ROOT, require, read, sha
from task_families.serial_assertions_v1.captures import token
from .bank import GOAL, DIR, Grader, replay
from .gate import CAPTURE, PLAN, RECEIPT, qualify

BASE = 'spmi_extended_readback_v1'
TASK = 'spmi_scoreboard_completion_v1'
RUNNER = 'task_families.spmi_scoreboard_v1.task'


def material(create=False):
    design, receipt = read(PLAN),read(RECEIPT)
    require(receipt['plan']==sha(PLAN),'Changed run plan')
    qualify(design,receipt['jobs'])
    probe = HOME/'readback-plan.json'
    config = read(probe)
    require(config['window']==sha(HOME/'window.json') and
            all(sha(ROOT/n)==h for n,h in config['sources'].items()), 'Changed tap')
    deps = {**read(CAPTURE)['sources'], **config['sources']}
    for f in [CAPTURE, PLAN, RECEIPT, probe, Path(__file__).resolve(), ROOT/DIR/'spec.md', ROOT/DIR/'gate.py',
              ROOT/'verification_resources/spmi_capture_v1/decode.py', HOME/'window.json']:
        deps[str(f.relative_to(ROOT))] = sha(f)
    meta = dict(task_id=TASK,base_task_id=BASE,condition='complete',goal=GOAL,deliverable='scoreboard.sv',
                gate_sha256=sha(RECEIPT))
    folder = ROOT/'tasks'/TASK
    content = {'spec.md':(ROOT/DIR/'spec.md').read_text(),'task.json':json.dumps(meta,indent=2)+'\n',
               'workspace/scoreboard.sv':'assign slot = ;\nassign alarm = ;\n'}
    if create:
        (folder/'workspace').mkdir(parents=True)
    for n,s in content.items():
        f = folder/n
        if create:
            with f.open('xb') as stream:
                stream.write(s.encode())
        require(f.read_bytes()==s.encode(),'Changed material')
        deps[str(f.relative_to(ROOT))] = sha(f)
    return meta,content,deps,design


def bind(plan):
    meta,_,deps,z = material()
    trial, = plan['trials']
    require(trial['task_id']==TASK and plan['runtime']==RUNNER and plan['feedback']=='category'
            and plan['start_condition']==meta['condition'] and plan['base_task_id']==BASE and plan['goal']==GOAL
            and sha(plan['config'])==z['config'] and deps.items()<=plan['source_files'].items()
            and run_v4.unchanged(plan),'Changed condition')
    bank = read(plan['selector_file'])
    receipt = read(CAPTURE)
    require(token(bank)==receipt['bank'],'Partial ledger')
    return Grader(plan['config'],bank,receipt['campaigns'])


def run(planfile,trial_id,out,sudo_password=None):
    g = bind(read(planfile))
    active = feedback.adapter(run_v4,None,g.goal,'category')
    active.graders = lambda key: (g.grade,lambda src,dest:g.grade(src,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)
