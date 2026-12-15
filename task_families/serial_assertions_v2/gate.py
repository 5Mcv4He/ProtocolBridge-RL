"""Re-run all original controls and two historical invalid proposals under a syntax-only change."""
from pathlib import Path
from hashlib import sha256

from environment.ahb_admission_v1 import write_new
from research.trajectory_uses import load_training
from task_families.diagnostics_v3.pool import HOME, ROOT, read, require, sha
from task_families.serial_assertions_v1 import gate, property as v1
from .grouping import BACKEND, replay, sources, parse


def historical(kind):
    require(kind in ('even', 'odd'), 'No grouped candidate for this obligation')
    eid = 'av3-s-00' if kind == 'even' else 'av3-s-02'
    folder = HOME/'S/exchange'/eid
    row, = [r for r in read(HOME/'S/results.json')['rows'] if r['trial_id']==eid]
    take, = load_training(folder/'manifest.json', row['manifest_sha256'])
    tests = [e for e in take['tool_events'] if e['executed'] and e['action']['tool']=='test']
    selected = tests[1]
    grade = row['grade_audit'][1]
    file = folder/'artifacts'/(grade['source_sha256']+'.txt')
    require(row['goal'] == kind and selected['observation_delivered'] and grade['reward'] is None
            and selected['observation']['status'] == 'INVALID' and grade['evaluation_role']=='public'
            and sha(file) == selected['observation']['source_sha256'] == grade['source_sha256'],
            'Unverified rejection')
    raw = file.read_bytes()
    try:
        v1.parse(raw)
    except ValueError:
        parse(raw)
        return file, dict(trial=eid, action=selected['action_index'], source_sha256=sha(file),
                          manifest_sha256=row['manifest_sha256'])
    raise ValueError('Already accepted by original grammar')


def challenges(kind):
    file, _ = historical(kind)
    grouped = file.read_text()
    require(grouped.count('|->') == 1, 'Expected same-cycle proposal')
    return [*gate.controls(kind), ('historical','public',grouped,'pass'),
            ('shifted','terminal',grouped.replace('|->','|=>'),'transition_mismatch'),
            ('open','public',grouped+'(', 'invalid_submission')]


def design(kind):
    old = HOME/(kind+'-gate-plan.json')
    record = read(old)
    path = str(Path(__file__).resolve().relative_to(ROOT))
    require(record == gate.design(kind, record['config_sha256']), 'Old criteria differ')
    _, origin = historical(kind)
    return dict(goal=kind, origin=origin, original_plan_sha256=sha(old), config_sha256=record['config_sha256'],
                dependencies={**record['dependencies'], **sources(), path:sha(ROOT/path)},
                expected=[dict(name=n, role=role, digest=sha256(code.encode()).hexdigest(), category=category)
                          for n, role, code, category in challenges(kind)],
                scope='Replay all v1 controls. Additional same file, shifted implication and unmatched grouping. '
                      'One VCS simulation per valid property, stop on mismatch. No retrospective credit.')


def qualify(plan, jobs):
    require(plan == design(plan['goal']) and len(jobs)==len(plan['expected']), 'Changed plan')
    old = read(HOME/(plan['goal']+'-gate-plan.json'))
    gate.qualify(old, jobs[:-3])
    prior = read(HOME/(plan['goal']+'-gate.json'))['jobs']
    for a, b in zip(prior, jobs):
        for key in ('source_sha256','category','actual_hits','false_alarms','missed','reward','capture'):
            require(a.get(key)==b.get(key), 'Changed engineering semantics')
    for row, j in zip(plan['expected'][-3:], jobs[-3:]):
        require(j['goal']==plan['goal'] and j['evaluation_role']==row['role']
                and row['digest']==j['source_sha256'] and j['category']==row['category'], 'Wrong challenge')
        if row['name']=='open':
            require(j['reward'] is None and not j['verification_complete'], 'Invalid bracket admitted')
        else:
            require(j['verification_complete'] and j['compile_exit']==j['simulation_exit']==0
                    and j['required_hits']==j['actual_hits']>0 and j['required_failures']>0
                    and j['reward']==int(row['name']=='historical')==int(j['missed']==j['false_alarms']==0),
                    'Unexpected assertion outcome')


def execute(kind, config, private, work, before):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    plan = design(kind)
    frozen = HOME/(kind+'-grouped-plan.json')
    if not frozen.exists():
        write_new(frozen, plan)
    require(plan == read(frozen) and sha(config)==plan['config_sha256'], 'Wrong deployment')
    g = gate.instantiate(kind, config, private)
    grader = BACKEND.Grader(config, g.bank, kind)
    jobs = []
    for name, role, code, category in challenges(kind):
        path, dest = work/(name+'.sv'), work/name
        if not path.exists():
            path.write_bytes(code.encode())
        require(path.read_bytes()==code.encode(), 'Changed input')
        if not dest.exists():
            before()
            grader.grade(path, dest, role)
        result = replay(grader, dest, role, sha(path))
        require(result['category']==category, 'Unexpected result on '+name)
        jobs.append(result)
    qualify(plan, jobs)
    proof = HOME/(kind+'-grouped.json')
    receipt = dict(plan_sha256=sha(frozen), jobs=jobs)
    if not proof.exists():
        write_new(proof, receipt)
    require(read(proof)==receipt, 'Changed receipt')
