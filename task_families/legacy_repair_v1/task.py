"""Admit a restricted repair start only after matched functional and role controls."""
import json
from hashlib import sha256
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from scripts.legacy_score_v1 import HOME, REV, FREEZE, ROOT, TASK, read, require, sha
from .combined import Grader, replay
from . import handoff
from .source import fixture, description, allowed

RUNNER = 'task_families.legacy_repair_v1.task'
PROOF = HOME/'legacy-adapter.json'
GOAL = 'bad_strobe'
CHALLENGE = HOME/'strobe-challenge.json'


HANDOFF = HOME/'handoff.json'
PIN_PLAN = HOME/'handoff-plan.json'


def validate_strobes(plan, evidence, terminal_suite):
    job, = evidence['jobs']
    z = read(plan)
    require(evidence['plan_sha256']==sha(plan) and z['adapter_plan']==sha(HOME/'legacy-adapter-plan.json')
            and job['source_sha256']==z['inputs']['live'] and job['suite_sha256']==terminal_suite
            and job['evaluation_role']=='terminal' and job['verification_complete']
            and job['reward']==1 and job['cross']==576, 'Different historical false positive')
    pins = read(HANDOFF)
    design = read(PIN_PLAN)
    require(pins['plan']==sha(PIN_PLAN) and design['adapter']==sha(PROOF)
            and design['window']==sha(HOME/'window.json') and design['trigger']==sha(plan)
            and design['seeds']==read(HOME/'legacy-adapter-plan.json')['seeds_commitment'],
            'Changed supplemental control suite')
    handoff.qualify(design,pins['jobs'])
    live, = [j for j in pins['jobs'] if j['source']==job['source_sha256']]
    require(live['mismatches']==48,'Same-source challenge absent')


def material(create=False):
    design = HOME/'legacy-adapter-plan.json'
    control = HOME/'legacy-control.json'
    gate = HOME/'legacy-plan.json'
    a, b, z, receipt = map(read, (gate, control, design, PROOF))
    require(a['commit'] == REV and a['freeze_sha256'] == sha(FREEZE)
            and b['plan_sha256'] == sha(gate) and b['audit_sha256'] == sha(ROOT/'scripts/legacy_score_v1.py')
            and z['control'] == sha(control) and z['config_sha256'] == a['configuration_sha256']
            and receipt['plan_sha256'] == sha(design), 'Different legacy execution')
    require(set(b['checks']) == {'reference','bad_strobe','bad_reset_response'}, 'Incomplete controls')
    for key, row in b['checks'].items():
        require(row['source_sha256'] == sha(ROOT/'fixtures'/(key+'.sv'))
                and row['reward'] == int(key=='reference'), 'Control identity differs')
    require(b['checks']['reference']['cross'] == 576, 'Insufficient cross coverage')
    require(allowed(GOAL, fixture('reference').encode()) and not allowed(GOAL, fixture('bad_reset_response').encode()),
            'Invalid repair domain')
    cases = [('public',GOAL,0), ('terminal','reference',1), ('heldout','reference',1),
             ('terminal','bad_reset_response',None)]
    require(len(receipt['jobs']) == len(cases), 'Incomplete role evidence')
    inputs = set()
    for (role, key, y), row in zip(cases, receipt['jobs']):
        require(row['source_sha256'] == sha(ROOT/'fixtures'/(key+'.sv')) and row['evaluation_role'] == role
                and row['goal'] == GOAL and row['reward'] == y, 'Wrong role verdict')
        if y is None:
            require(not row['verification_complete'] and row['category']=='invalid_submission', 'Wrong scope')
        else:
            require(row['verification_complete'] and row['compile_exit'] == 0
                    and (row['category']=='transaction_functional_error' if not y
                         else row['cases']==22 and row['cross']==576), 'Incomplete simulation')
            inputs.add(row['suite_sha256'])
    require(len(inputs)==3, 'Undifferentiated suites')
    challenge = HOME/'strobe-challenge-plan.json'
    validate_strobes(challenge, read(CHALLENGE), receipt['jobs'][1]['suite_sha256'])
    deps = dict(z['sources'])
    expected = {'scripts/legacy_score_v1.py','task_families/legacy_repair_v1/grade.py',
                'task_families/legacy_repair_v1/source.py'}
    require(set(deps) == expected and all(sha(ROOT/n) == h for n,h in deps.items()), 'Changed adapter')
    deps.update(handoff.dependencies())
    for f in [Path(__file__).resolve(),Path(__file__).with_name('combined.py'), HANDOFF, PIN_PLAN, FREEZE, gate, control, design, PROOF, challenge, CHALLENGE, ROOT/'tasks'/TASK/'spec.md',
              *[ROOT/'fixtures'/(key+'.sv') for key in b['checks']]]:
        deps[str(f.relative_to(ROOT))] = sha(f)
    meta = dict(task_id=TASK+'_strobe_repair_v2', base_task_id=TASK, goal=GOAL, deliverable='bridge.sv',
                gate_sha256=sha(PROOF), condition='restricted_repair')
    files = {'spec.md': description(GOAL).replace('The complete original requirements follow.',
             'The grader independently changes idle WSTRB after each accepted data beat. Only a passing '
             'handoff proceeds to the full original campaign.\n\nThe complete original requirements follow.'), 'task.json': json.dumps(meta,indent=2)+'\n',
             'workspace/bridge.sv':fixture(GOAL)}
    folder = ROOT/'tasks'/meta['task_id']
    if create:
        (folder/'workspace').mkdir(parents=True)
    for n, content in files.items():
        path = folder/n
        if create:
            with path.open('xb') as f:
                f.write(content.encode())
        require(path.read_bytes()==content.encode(), 'Wrong repair start')
        deps[str(path.relative_to(ROOT))] = sha(path)
    return meta, files, deps, z


def bind(plan):
    meta, _, deps, z = material()
    trial, = plan['trials']
    require(plan['runtime'] == RUNNER and plan['base_task_id'] == TASK and plan['goal'] == GOAL
            and plan['feedback'] == 'category' and meta['task_id'] == trial['task_id']
            and plan['start_condition'] == meta['condition'] and deps.items() <= plan['source_files'].items()
            and sha(plan['legacy_config']) == z['config_sha256'] and sha(plan['selector_file']) == z['seeds_commitment']
            and run_v4.unchanged(plan), 'Legacy admission mismatch')
    require(sha(plan['config'])==read(PIN_PLAN)['config'],'Different pin runner')
    return Grader(plan)


def run(planfile, trial_id, out, sudo_password=None):
    g = bind(read(planfile))
    active = feedback.adapter(run_v4, None, g.goal, 'category')
    active.graders = lambda key: (g.grade, lambda src, dest: g.grade(src, dest, 'heldout'))
    return active.run(planfile, trial_id, out, sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)
