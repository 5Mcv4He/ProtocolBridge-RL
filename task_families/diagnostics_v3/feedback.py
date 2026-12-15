"""Reuse measured FIFO diagnostics only on unrestricted trace rewrites."""
from pathlib import Path

from environment import activity_feedback_v1 as evidence
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from . import reduction
from .pool import ROOT, read, require, sha

RUNNER = 'task_families.diagnostics_v3.feedback'
SOURCE = 'task_families/diagnostics_v3/feedback.py'


def bind(plan):
    require(plan['runtime'] == RUNNER and plan['start_condition'] == 'restart'
            and plan['feedback'] in ('category', 'constraints')
            and plan['source_files'].get(SOURCE) == sha(ROOT/SOURCE), 'Wrong diagnostic condition')
    # Same material, selector and grading path. The only change is public session rendering.
    return reduction.bind(dict(plan, runtime=reduction.RUNNER, feedback='category'))


def run(planfile, trial_id, out, sudo_password=None):
    plan = read(planfile)
    g = bind(plan)
    active = evidence.adapter(run_v4, g.c, g.goal, plan['feedback'])
    active.graders = lambda key: (g.grade, lambda src, dest: g.grade(src, dest, 'heldout'))
    return active.run(planfile, trial_id, out, sudo_password)


def check(folder):
    plan = read(Path(folder)/'freeze.json')
    g = bind(plan)
    return evidence.adapter(check_native_replay_v4, g.c, g.goal, plan['feedback']).check(folder)
