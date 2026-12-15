"""Expose public alarm timing for a completed FIFO test, without suggesting a suffix."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from task_families.diagnostics_v1.objects import parse, LEGAL, controls, predict
from . import task

RUNNER = 'task_families.fifo_extension_v1.observed'
SOURCE = 'task_families/fifo_extension_v1/observed.py'
replay = task.replay


def alarms(c,goal,raw,receipt):
    task.require(receipt['evaluation_role']=='public' and receipt['goal']==goal==task.GOAL
                 and receipt['source_sha256']==sha256(raw).hexdigest(), 'Unmatched public observation')
    if receipt['category']=='invalid_submission':
        return None
    task.require(receipt['verification_complete'] and receipt['category']=='insufficient_detection'
                 and receipt['reward']==0 and receipt['compile_exit']==receipt['simulation_exit']==0,
                 'Alarm evidence not available')
    rows = parse(c,raw)
    # The inherited verifier requires every measured bit to agree with this ledger.
    traces = [predict(c,rows,k) for k in LEGAL+controls(c)]
    task.require(traces[0]==traces[1] and len(traces)==6 and receipt['checked']==6*len(rows)
                 and receipt['distinct_signatures']==len(set(traces))
                 and receipt['detected']==sum(t!=traces[0] for t in traces[2:]),'Incomplete comparison')
    return dict(order='Correct, then faults 1 through 4 in spec order. One alarm bit per cycle.',
                traces=[''.join(map(str,t)) for t in traces[1:]])


def adapter(module, c):
    spec = spec_from_file_location(feedback.__name__+'_observed',feedback.__file__)
    copy = module_from_spec(spec)
    spec.loader.exec_module(copy)
    copy.diagnostic = alarms
    return copy.adapter(module,c,task.GOAL,'constraints')


def bind(plan):
    task.require(plan['runtime']==RUNNER and plan['feedback']=='public_alarms'
                 and plan['source_files'].get(SOURCE)==task.sha(__file__),'Wrong public profile')
    return task.bind(dict(plan,runtime=task.RUNNER,feedback='category'))


def run(planfile,trial_id,out,sudo_password=None):
    grader = bind(task.read(planfile))
    active = adapter(run_v4,grader.c)
    active.graders = lambda key:(grader.grade,lambda src,dest:grader.grade(src,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    grader = bind(task.read(Path(folder)/'freeze.json'))
    return adapter(check_native_replay_v4,grader.c).check(folder)
