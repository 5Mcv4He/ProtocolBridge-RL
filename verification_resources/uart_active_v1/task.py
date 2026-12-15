"""Produce and bind one receiver-side coverage exercise, separate from the TX tasks."""
from pathlib import Path
from importlib.util import module_from_spec, spec_from_file_location
import json

from environment.native_tools import run_v4
from scripts.check_native_replay_v4 import check as replay
from .bank import ROOT, TASK, GOAL, DIR, Grader, require, read, sha, sources

RUNNER = 'verification_resources.uart_active_v1.task'
CAMPAIGN = ROOT/'experiments/activity-v2'
SPEC = """# Cover UART receive transitions

Edit only `frames.json`. Supply a JSON array of 1–8 unsigned decimal byte
values (0 to 255), up to 256 UTF-8 bytes. Each test starts from reset.

An active transmitter sends the bytes in order with idle gaps, one low
start bit, eight data bits least significant first, no parity and one high
stop bit. A good receiver emits each input byte once, with a one-cycle
valid pulse. Consecutive bytes mean adjacent frames, regardless of idle time.

Design a sequence that makes **each** of four separate output adapters
disagree with the good receiver at least once.

* Force data bit 7 to zero.
* Exchange bits 0 and 7.
* Drop a receive event when its byte equals the preceding input byte.
* Invert bit 0 when bit 7 falls from one input byte to the next.

Also cover the interaction in one contiguous triple. The first two
bytes must be identical with bit 7 set, and the third must have bit 7
clear. Separate occurrences elsewhere cannot replace this triple.

Use test for the public result and submit to freeze the file. Invalid
format gets no score. A valid sequence missing any requirement scores
zero. Independent evaluation varies the idle timing.
"""


def material():
    freeze=CAMPAIGN/'uart-plan.json'
    proof=CAMPAIGN/'uart-proof.json'
    plan,gate=read(freeze),read(proof)
    jobs=gate['jobs']
    require(gate['plan_sha256']==sha(freeze) and plan['sources']==sources()
            and len(jobs)==len(plan['expected'])==5 and
            [j['reward'] for j in jobs]==[1,0,1,0,None] and
            all(jobs[1]['hits']) and not jobs[1]['joint'], 'Incomplete control set')
    for j,x in zip(jobs,plan['expected']):
        require(j['evaluation_role']==x['role'] and j['source_sha256']==x['source_sha256']
                and j['reward']==x['reward'] and j['goal']==GOAL, 'Changed challenge')
        if x['reward'] is not None:
            require(j['verification_complete'] and j['simulation_exit']==j['compile_exit']==0
                    and j['frames']==j['pulse_violations_detected'] and j['pin_samples']==10*j['frames']
                    and j['reward']==int(all(j['hits']) and j['joint']), 'Invalid UART qualification')
    meta=dict(task_id=TASK,base_task_id=TASK,goal=GOAL,deliverable='frames.json',
              condition='uart-active-v1',gate_sha256=sha(proof))
    files={'task.json':json.dumps(meta,indent=2)+'\n','spec.md':SPEC,'workspace/frames.json':'[]\n'}
    deps=sources()
    for file in [freeze,proof,ROOT/DIR/'task.py',ROOT/'environment/native_tools/run_v4.py']:
        deps[str(file.relative_to(ROOT))]=sha(file)
    return meta,files,deps,plan


def bind(plan):
    meta,files,deps,receipt=material()
    trial,=plan['trials']
    require(plan['runtime']==RUNNER and plan['goal']==GOAL and plan['base_task_id']==trial['task_id']==TASK
            and sha(plan['config'])==receipt['config_sha256']
            and sha(plan['vip_config'])==plan['config_sha256']==receipt['vip_config_sha256'],
            'Wrong profile')
    for name,text in files.items():
        file=ROOT/'tasks'/TASK/name
        require(file.read_bytes()==text.encode(),'Changed task material')
        deps[str(file.relative_to(ROOT))]=sha(file)
    require(deps.items()<=plan['source_files'].items() and run_v4.unchanged(plan),'Changed source')
    return Grader(plan['config'],plan['vip_config'])


def run(planfile,trial_id,out,sudo_password=None):
    grader=bind(read(planfile))
    spec=spec_from_file_location('environment.native_tools.uart',run_v4.__file__)
    active=module_from_spec(spec)
    spec.loader.exec_module(active)
    active.graders=lambda key:(grader.grade,lambda source,dest:grader.grade(source,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return replay(folder)


if __name__=='__main__':
    _,files,_,_=material()
    folder=ROOT/'tasks'/TASK
    (folder/'workspace').mkdir(parents=True)
    for name,text in files.items():
        (folder/name).write_text(text)
