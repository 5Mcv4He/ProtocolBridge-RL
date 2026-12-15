"""A second admission cohort with the same diagnostic criteria and distinct receipts."""
import json
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from task_families.diagnostics_v1 import generate as old
from task_families.diagnostics_v1.bank import Grader
from task_families.diagnostics_v2.batch import OLD, ROOT, qualify, read, require, sha
from task_families.diagnostics_v2.pool import query as previous

HOME = ROOT / 'experiments/activity-v3'
RUNNER = 'task_families.diagnostics_v3.pool'


def material(base, goal, create=False):
    require(any(previous(base=base, goal=goal, status='candidate')), 'Not an unqualified candidate')
    freeze = HOME / 'gates' / (base + '-plan.json')
    proof = HOME / 'gates' / (base + '.json')
    z, r = read(freeze), read(proof)
    require(r['plan_sha256'] == sha(freeze) and z['contract']['task_id'] == base
            and goal in z['manifests'], 'Wrong object, objective or gate')
    qualify(z, r)
    meta = dict(task_id='diag_'+goal+'_'+base, base_task_id=base, goal=goal,
                deliverable='tests.json', condition='diagnostics-batch-v3',
                gate_sha256=sha(proof), candidate_sha256=z['manifests'][goal])
    files = {'task.json': json.dumps(meta, indent=2)+'\n', 'workspace/tests.json': '[]\n',
             'spec.md': old.describe(z['contract'], goal)}
    deps = dict(z['sources'])
    for f in [freeze, proof, Path(__file__).resolve(), OLD/'candidates.json', OLD/'objects.json',
              ROOT/'environment/native_tools/run_v4.py', ROOT/'environment/diagnostic_input_v1.py',
              ROOT/'scripts/diagnostic_candidates_v1.py', Path(old.__file__).resolve()]:
        deps[str(f.relative_to(ROOT))] = sha(f)
    folder = ROOT/'tasks'/meta['task_id']
    if create:
        (folder/'workspace').mkdir(parents=True)
    for name, content in files.items():
        path = folder/name
        if create:
            with path.open('xb') as stream:
                stream.write(content.encode())
        require(path.read_bytes() == content.encode(), 'Changed task package')
        deps[str(path.relative_to(ROOT))] = sha(path)
    return meta, files, deps, z


def query(domain=None, base=None, goal=None, fault=None, status=None):
    for row in previous(domain, base, goal, fault):
        if row['status'] == 'candidate' and (HOME/'gates'/(row['base']+'.json')).is_file():
            meta, _, _, _ = material(row['base'], row['goal'])
            row.update(status='qualified', task_id=meta['task_id'], gate=meta['gate_sha256'], runtime=RUNNER)
        if not status or status == row['status']:
            yield row


def bind(plan):
    trial, = plan['trials']
    meta, _, deps, z = material(plan['base_task_id'], plan['goal'])
    require(plan['runtime'] == RUNNER and meta['task_id'] == trial['task_id']
            and sha(plan['selector_file']) == z['reserved_commitment']
            and sha(plan['config']) == z['config_sha256'] and deps.items() <= plan['source_files'].items()
            and run_v4.unchanged(plan), 'Deployment mismatch')
    grader = Grader(z['contract'], plan['goal'], plan['config'], read(plan['selector_file'])['bit'])
    grader.transport = feedback.ShortJob(plan['config'])
    return grader


def run(planfile, trial_id, out, sudo_password=None):
    plan = read(planfile)
    g = bind(plan)
    active = feedback.adapter(run_v4, g.c, g.goal, plan['feedback'])
    active.graders = lambda key: (g.grade, lambda source, dest: g.grade(source, dest, 'heldout'))
    return active.run(planfile, trial_id, out, sudo_password)


def check(folder):
    plan = read(Path(folder)/'freeze.json')
    g = bind(plan)
    return feedback.adapter(check_native_replay_v4, g.c, g.goal, plan['feedback']).check(folder)
