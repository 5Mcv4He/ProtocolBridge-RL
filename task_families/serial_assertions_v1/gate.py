"""Qualification for assertion writing and repair. Gates are local to one signal bank."""
from hashlib import sha256
from pathlib import Path

from environment.ahb_admission_v1 import write_new
from task_families.diagnostics_v3.pool import HOME, ROOT, read, require, sha
from .bank import Grader, sources, replay
from .captures import token

SIGNALS = HOME/'signals.json'
OBJECTS = {'even': 'uart', 'odd': 'spmi', 'pulse': 'uart'}


def controls(kind):
    target = {'even': 'parity == ^data', 'odd': 'parity != ^data', 'pulse': '!valid'}[kind]
    alternate = {'even': '^data == parity', 'odd': '^data != parity', 'pulse': "valid == 1'b0"}[kind]
    op = '|=>' if kind == 'pulse' else '|->'
    good = f'valid {op} {target}'
    return [
        ('reference', 'public', good, 'pass'),
        ('alternate', 'terminal', f"(valid == 1'b1) {op} ({alternate});", 'pass'),
        ('timing', 'terminal', good.replace(op, '|->' if op == '|=>' else '|=>'), 'transition_mismatch'),
        ('always', 'public', f"valid {op} 1'b0", 'transition_mismatch'),
        ('never', 'terminal', f"valid {op} 1'b1", 'transition_mismatch'),
        ('vacuous', 'public', "1'b0 |-> 1'b1", 'missing_activity'),
        ('extra', 'public', good+'; endmodule', 'invalid_submission'),
        ('reserved', 'heldout', good, 'pass')]


def design(kind, config_hash):
    record = read(SIGNALS)
    deps = dict(record['sources'], **sources())
    deps[str(Path(__file__).resolve().relative_to(ROOT))] = sha(__file__)
    require(all(sha(ROOT/n) == h for n, h in deps.items()), 'Changed acquisition or gate code')
    expected = [dict(name=n, role=role, digest=sha256(code.encode()).hexdigest(), category=category)
                for n, role, code, category in controls(kind)]
    return dict(goal=kind, dependencies=deps, signal_sha256=sha(SIGNALS), config_sha256=config_hash,
                expected=expected, stop='One compile and simulation per valid control. Stop on first mismatch.')


def qualify(plan, jobs):
    require(plan == design(plan['goal'], plan['config_sha256']) and len(jobs) == len(plan['expected']),
            'Changed plan or missing controls')
    archives = set()
    for row, result in zip(plan['expected'], jobs):
        require(result['source_sha256'] == row['digest'] and result['evaluation_role'] == row['role']
                and result['category'] == row['category'] and result['goal'] == plan['goal'], 'Wrong case')
        if row['category'] == 'invalid_submission':
            require(result['reward'] is None and not result['verification_complete']
                    and 'evidence_sha256' not in result, 'Unsafe submission accepted')
            continue
        require(result['compile_exit'] == result['simulation_exit'] == 0 and result['verification_complete']
                and result['vcs'] == 'O-2018.09-SP2_Full64' and result['required_failures'] > 0
                and result['required_hits'] > result['required_failures'] and result['checked'] > result['required_hits']
                and result['evidence_sha256'] not in archives and len(result['evidence_sha256']) == 64,
                'Invalid or duplicated execution')
        archives.add(result['evidence_sha256'])
        passed = row['category'] == 'pass'
        require(result['reward'] == int(passed)
                and passed == (result['missed'] == result['false_alarms'] == 0
                               and result['actual_hits'] == result['required_hits']), 'Wrong verdict')
        if row['name'] == 'always':
            require(result['false_alarms'] > 0, 'No false alarm challenge')
        if row['name'] == 'never':
            require(result['missed'] == result['required_failures'], 'No missed error challenge')
        if row['name'] == 'vacuous':
            require(result['actual_hits'] == 0, 'Vacuity escaped')


def instantiate(kind, config, private):
    bank = read(private)
    require(token(bank) == read(SIGNALS)['banks_sha256'], 'Wrong capture bank')
    return Grader(config, bank[OBJECTS[kind]], kind)


def execute(kind, config, private, work, before):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    plan = design(kind, sha(config))
    frozen = HOME/(kind+'-gate-plan.json')
    if not frozen.exists():
        write_new(frozen, plan)
    require(read(frozen) == plan, 'Plan differs')
    grader = instantiate(kind, config, private)
    jobs = []
    for name, role, code, category in controls(kind):
        path, dest = work/(name+'.sv'), work/name
        if not path.exists():
            path.write_bytes(code.encode())
        require(path.read_bytes() == code.encode(), 'Changed control')
        if not dest.exists():
            before()
            grader.grade(path, dest, role)
        result = replay(grader, dest, role, sha(path))
        require(result['category'] == category, 'Unexpected result on '+name)
        jobs.append(result)
    qualify(plan, jobs)
    proof = HOME/(kind+'-gate.json')
    receipt = dict(plan_sha256=sha(frozen), jobs=jobs)
    if not proof.exists():
        write_new(proof, receipt)
    require(read(proof) == receipt, 'Receipt differs')
