"""Single-variable prompt study on the frozen native v3 protocol."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json

from environment.native_tools import run_v3

REMINDER = (" A text reply does not deliver your work. You must explicitly call submit. "
            "A public PASS is not a submission. Before submitting, check that the current "
            "file is the version you intend to deliver.")


def prompt(arm, *args):
    if arm not in ('A', 'B'):
        raise ValueError('unknown prompt arm')
    return run_v3.prompt(*args) + (REMINDER if arm == 'B' else '')


def run(planfile, trial_id, out, sudo_password=None):
    plan = json.loads(Path(planfile).read_text())
    if plan['source_files']['research/submission_guidance_v2.py'] != run_v3.sha(__file__):
        raise ValueError('unbound prompt adapter')
    # Load a private module instance. Never change the original runner or
    # relax its prompt equality check, including in other sessions.
    spec = spec_from_file_location('environment.native_tools.guided_v2', run_v3.__file__)
    session = module_from_spec(spec)
    spec.loader.exec_module(session)
    session.prompt = lambda *args: prompt(plan['arm'], *args)
    return session.run(planfile, trial_id, out, sudo_password)
