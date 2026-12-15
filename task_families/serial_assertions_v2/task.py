"""An opt-in syntax profile, not a new receiver, error or reward objective."""
import json
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from task_families.diagnostics_v3.pool import HOME, ROOT, read, require, sha
from task_families.serial_assertions_v1 import task as previous
from .gate import BACKEND, gate, qualify, historical
from .grouping import replay

RUNNER = 'task_families.serial_assertions_v2.task'


def material(kind, create=False):
    parent, files, deps, _ = previous.material(kind, 'write')
    plan, proof = HOME/(kind+'-grouped-plan.json'), HOME/(kind+'-grouped.json')
    z, receipt = read(plan), read(proof)
    require(z['goal']==kind and receipt['plan_sha256']==sha(plan), 'Changed gate')
    qualify(z, receipt['jobs'])
    source, _ = historical(kind)
    deps.update(z['dependencies'])
    for path in [Path(__file__).resolve(), plan, proof, HOME/'S/results.json',
                 source.parent.parent/'manifest.json', source]:
        deps[str(path.relative_to(ROOT))] = sha(path)
    meta = dict(parent, task_id='serial_'+kind+'_grouped_v2', parent=parent['task_id'],
                gate_sha256=sha(proof), syntax='redundant_grouping')
    files['spec.md'] = files['spec.md'].replace('One pair of parentheses may surround a whole side.',
        'Parentheses may surround individual atoms or whole sides, including nested pairs.')
    require('nested pairs' in files['spec.md'], 'Missing syntax update')
    files['task.json'] = json.dumps(meta, indent=2)+'\n'
    folder = ROOT/'tasks'/meta['task_id']
    if create:
        (folder/'workspace').mkdir(parents=True)
    for name, text in files.items():
        path = folder/name
        if create:
            with path.open('xb') as f:
                f.write(text.encode())
        require(path.read_bytes()==text.encode(), 'Changed property task')
        deps[str(path.relative_to(ROOT))] = sha(path)
    return meta, files, deps, z


def bind(plan):
    trial, = plan['trials']
    meta, _, deps, z = material(plan['goal'])
    require(plan['runtime']==RUNNER and trial['task_id']==meta['task_id'] and plan['feedback']=='category'
            and plan['start_condition']=='write' and plan['base_task_id']==meta['base_task_id']
            and sha(plan['config'])==z['config_sha256'] and deps.items()<=plan['source_files'].items()
            and run_v4.unchanged(plan), 'Mismatched syntax profile')
    g = gate.instantiate(plan['goal'], plan['config'], plan['selector_file'])
    return BACKEND.Grader(plan['config'], g.bank, plan['goal'])


def run(planfile, trial_id, out, sudo_password=None):
    g = bind(read(planfile))
    active = feedback.adapter(run_v4, None, g.goal, 'category')
    active.graders = lambda key: (g.grade, lambda src, dest: g.grade(src, dest, 'heldout'))
    return active.run(planfile, trial_id, out, sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)
