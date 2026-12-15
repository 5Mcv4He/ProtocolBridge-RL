"""Separate preserved diagnostic power from size on a legal public subsequence."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from . import task

RUNNER = 'task_families.probe_reduction_v1.observed'
SOURCE = 'task_families/probe_reduction_v1/observed.py'
replay = task.replay


def observe(g, raw, result):
    task.require(result['evaluation_role']=='public' and result['source_sha256']==sha256(raw).hexdigest()
                 and result['goal']==task.GOAL, 'Wrong observation input')
    if result['category']=='invalid_submission':
        return dict(scope='Only delete whole rows. Preserve every value and the original order.')
    rows = task.parse(g.c,raw)
    width = 2 + len(task.controls(g.c))
    count = result['distinct_signatures']
    task.require(task.deletion_only(g.initial,rows) and result['verification_complete']
                 and result['compile_exit']==result['simulation_exit']==0 and result['checked']==width*len(rows)
                 and 1<=count<width and result['reward']==int(count==width-1 and len(rows)==g.limit),
                 'Public signals do not support this conclusion')
    return dict(length=len(rows),minimum_met=len(rows)==g.limit,distinct=count,required=width-1)


def bind(plan):
    task.require(plan['runtime']==RUNNER and plan['feedback']=='public_counts'
                 and plan['source_files'].get(SOURCE)==task.sha(__file__),'Wrong profile')
    return task.bind(dict(plan,runtime=task.RUNNER,feedback='category'))


def adapter(module,g):
    spec = spec_from_file_location(task.feedback.__name__+'_trim',task.feedback.__file__)
    copy = module_from_spec(spec)
    spec.loader.exec_module(copy)
    copy.diagnostic = lambda c,goal,raw,r:observe(g,raw,r)
    return copy.adapter(module,g.c,task.GOAL,'constraints')


def run(planfile,trial_id,out,sudo_password=None):
    g = bind(task.read(planfile))
    active = adapter(task.run_v4,g)
    active.graders = lambda key:(g.grade,lambda src,dest:g.grade(src,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    g = bind(task.read(Path(folder)/'freeze.json'))
    return adapter(task.check_native_replay_v4,g).check(folder)
