"""Derive a trace minimization exercise from an observed overlong FIFO reproducer."""
from hashlib import sha256
import json
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.ahb_admission_v1 import write_new
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from scripts.diagnostic_replay_v1 import replay as original
from scripts.exchange_reduction_v1 import deletion_only, derive
from task_families.diagnostics_v1.bank import Grader, parse
from task_families.diagnostics_v2 import pool
from .pool import HOME, ROOT, read, require, sha

RUNNER = 'task_families.diagnostics_v3.reduction'
GOAL = 'shortest_exchange'
CONDITIONS = ('restart', 'reduce')
PROOF = HOME/'reduction.json'


def origin(group, trial, action):
    src, meta, initial, minimum = derive(group, trial, action)
    base = meta['base_task_id']
    _, files, deps, z = pool.material(base, GOAL)
    for f in [Path(__file__).resolve(), ROOT/'scripts/exchange_reduction_v1.py',
              ROOT/'scripts/diagnostic_replay_v1.py', src.resolve(),
              pool.HOME/group/'results.json', src.parent.parent/'manifest.json']:
        deps[str(f.relative_to(ROOT))] = sha(f)
    return dict(group=group, trial=trial, action=action, initial=sha(src), parent=meta['task_id'],
                base=base, gate=meta['gate_sha256'], dependencies=deps), initial, minimum, z, files, src


class Reducer(Grader):
    def __init__(self, z, initial, config, selector, restricted):
        super().__init__(z['contract'], GOAL, config, selector)
        self.initial = initial
        self.restricted = restricted
        self.transport = feedback.ShortJob(config)

    def rejection(self, raw, role):
        require(role in ('terminal', 'public', 'heldout'), 'Wrong role')
        try:
            rows = parse(self.c, raw)
        except ValueError:
            return None  # standard invalid-input path
        if self.restricted and not deletion_only(self.initial, rows):
            return dict(schema='ordered-subsequence-v1', evaluation_role=role,
                        category='invalid_submission', reward=None, verification_complete=False,
                        goal=GOAL, grader_sha256=sha(__file__), source_sha256=sha256(raw).hexdigest())

    def grade(self, source, out, role):
        raw = Path(source).read_bytes()
        rejection = self.rejection(raw, role)
        if rejection is not None:
            Path(out).mkdir(parents=True)
            (Path(out)/'candidate.json').write_bytes(raw)
            write_new(Path(out)/'result.json', rejection)
            return rejection
        result = super().grade(source, out, role)
        require(result['source_sha256'] == sha256(raw).hexdigest(), 'Changed file')
        return result


def replay(grader, path, role, digest):
    rejection = grader.rejection((path/'candidate.json').read_bytes(), role)
    if rejection is None:
        return original(grader, path, role, digest)
    require(rejection['source_sha256'] == digest and rejection == read(path/'result.json')
            and not (path/'deployment.json').exists(), 'Unbound invalid input')
    return rejection


def cases(initial, minimum):
    swapped = [minimum[0], minimum[2], minimum[1], *minimum[3:]]
    edited = [r[:] for r in minimum]
    edited[0][2] ^= 1  # immaterial to FIFO but not a deletion
    require(not deletion_only(initial, swapped) and not deletion_only(initial, edited),
            'Challenge does not distinguish retention')
    return [('original', True, initial, 0), ('minimum', True, minimum, 1),
            ('too_short', True, minimum[:-1], 0), ('reorder', True, swapped, None),
            ('edit', True, edited, None), ('unrestricted_swap', False, swapped, 1),
            ('unrestricted_edit', False, edited, 1)]


def material(condition, create=False):
    require(condition in CONDITIONS, 'Unknown restriction')
    proof = read(PROOF)
    obj = proof['origin']
    source, initial, minimum, z, files, src = origin(obj['group'], obj['trial'], obj['action'])
    require(source == obj, 'Changed lineage')
    checks = cases(initial, minimum)
    require(len(checks) == len(proof['jobs']), 'Missing checks')
    for job, (key, restrict, rows, reward) in zip(proof['jobs'], checks):
        raw = src.read_bytes() if key == 'original' else json.dumps(rows).encode()
        require(job['case'] == key and job['source_sha256'] == sha256(raw).hexdigest()
                and job['evaluation_role'] == 'terminal' and job['reward'] == reward
                and job['goal'] == GOAL and job['verification_complete'] == (reward is not None),
                'Wrong reduction proof')
        if reward is None:
            require(job['schema'] == 'ordered-subsequence-v1' and job['category'] == 'invalid_submission',
                    'Missing deletion check')
        else:
            require(job['compile_exit'] == job['simulation_exit'] == 0 and job['checked'] == 6*len(rows)
                    and job['category'] == ('pass' if reward else 'insufficient_detection')
                    and len(job['evidence_sha256']) == 64, 'Incomplete run')
    meta = dict(task_id='diag_'+condition+'_'+source['base'], base_task_id=source['base'],
                goal=GOAL, condition=condition, gate_sha256=sha(PROOF), deliverable='tests.json')
    deps = dict(source['dependencies'])
    deps[str(PROOF.relative_to(ROOT))] = sha(PROOF)
    files['workspace/tests.json'] = src.read_text()
    if condition == 'reduce':
        files['spec.md'] += ('\nOnly delete whole rows of the original array. Preserve the order and every '
                             'integer of retained rows, including unused pins. Whitespace may change.\n')
    files['task.json'] = json.dumps(meta, indent=2)+'\n'
    folder = ROOT/'tasks'/meta['task_id']
    if create:
        (folder/'workspace').mkdir(parents=True)
    for key, content in files.items():
        path = folder/key
        if create:
            with path.open('xb') as f:
                f.write(content.encode())
        require(path.read_bytes() == content.encode(), 'Material changed')
        deps[str(path.relative_to(ROOT))] = sha(path)
    return meta, files, deps, z


def bind(plan):
    trial, = plan['trials']
    condition = plan['start_condition']
    meta, files, deps, z = material(condition)
    require(plan['runtime'] == RUNNER and trial['task_id'] == meta['task_id']
            and plan['feedback'] == 'category' and plan['goal'] == GOAL
            and plan['base_task_id'] == meta['base_task_id']
            and sha(plan['selector_file']) == z['reserved_commitment']
            and sha(plan['config']) == z['config_sha256'] and deps.items() <= plan['source_files'].items()
            and run_v4.unchanged(plan), 'Wrong condition')
    return Reducer(z, json.loads(files['workspace/tests.json']), plan['config'],
                   read(plan['selector_file'])['bit'], condition == 'reduce')


def run(planfile, trial_id, out, sudo_password=None):
    g = bind(read(planfile))
    active = feedback.adapter(run_v4, g.c, GOAL, 'category')
    active.graders = lambda key: (g.grade, lambda src, dest: g.grade(src, dest, 'heldout'))
    return active.run(planfile, trial_id, out, sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)
