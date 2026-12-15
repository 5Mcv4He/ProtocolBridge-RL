"""Disclose misplaced public constraints only. Never return target values or another role's data."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from . import task
from .bank import TARGET, parse

RUNNER = 'task_families.io_timing_v1.feedback'
SOURCE = 'task_families/io_timing_v1/feedback.py'
replay = task.replay


def diagnostic(c,goal,raw,result):
    task.require(result['source_sha256']==sha256(raw).hexdigest() and result['evaluation_role']=='public'
                 and result['schema']=='io-constraint-v1' and goal==result['goal']==task.GOAL,
                 'Unmatched diagnostic')
    if result['category']=='invalid_submission':
        try:
            parse(raw)
        except ValueError:
            return dict(constraint='Use all four ports once with integer pairs in ps. Each must satisfy -3000 <= min <= max <= 3000.')
        raise ValueError('Valid input rejected')
    values = parse(raw)
    task.require(result['category']=='transaction_mismatch' and result['verification_complete']
                 and result['checks']==8 and result['reward']==0 and result['period_ns']==10
                 and result['applied_ps']==values and values!=TARGET,'Unverified measurement')
    return dict(mismatched=[k+'.'+label for k in TARGET for i,label in enumerate(('min','max'))
                            if values[k][i]!=TARGET[k][i]])


def bind(plan):
    task.require(plan['runtime']==RUNNER and plan['feedback']=='public_fields'
                 and plan['source_files'].get(SOURCE)==task.sha(__file__),'Wrong feedback profile')
    return task.bind(dict(plan,runtime=task.RUNNER,feedback='category'))


def adapter(module):
    spec = spec_from_file_location(task.feedback.__name__+'_timing',task.feedback.__file__)
    copy = module_from_spec(spec)
    spec.loader.exec_module(copy)
    copy.diagnostic = diagnostic
    return copy.adapter(module,None,task.GOAL,'constraints')


def run(planfile,trial_id,out,sudo_password=None):
    g = bind(task.read(planfile))
    active = adapter(task.run_v4)
    active.graders = lambda key:(g.grade,lambda src,dest:g.grade(src,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(task.read(Path(folder)/'freeze.json'))
    return adapter(task.check_native_replay_v4).check(folder)
