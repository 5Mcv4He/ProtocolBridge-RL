"""Materialize a serial property task only after signal and assertion qualification."""
import json
from pathlib import Path

from environment import activity_feedback_v1 as feedback
from environment.native_tools import run_v4
from scripts import check_native_replay_v4
from task_families.diagnostics_v3.pool import HOME, ROOT, read, require, sha
from .bank import replay
from .gate import OBJECTS, SIGNALS, instantiate, qualify

RUNNER = 'task_families.serial_assertions_v1.task'
OBJECT = {'uart': 'uart_rx_8e1_boundary_v1', 'spmi': 'spmi_extended_write_payload_v1'}
TARGET = {
    'even': 'At each valid UART receive event the eight data bits and parity bit together must have even parity.',
    'odd': 'At each valid SPMI extended write payload event the eight data bits and parity bit together must have odd parity.',
    'pulse': 'Each UART valid sample requires valid to be low at the next clock. Consecutive high samples violate this rule.'
}


def describe(kind, form):
    return f"""# {form.capitalize()} the receiver assertion

{TARGET[kind]} Check every asserted valid cycle, even a repeated byte.
Idle data and parity may be arbitrary. A high reset disables checking and
cancels pending obligations. The harness supplies the clock and reset clause.

Submit only the body of one SystemVerilog concurrent assertion in
`property.sv`. The template is `assert property (@(posedge clk) disable
iff(reset) BODY)`. Write an antecedent, one implication operator and a
consequent. Use `|->` for the same sample or `|=>` for the next. An optional
trailing semicolon is accepted. No module, comments or other statements.

Each side is an atom or two atoms joined by `==`, `!=`, `&&` or `||`.
One pair of parentheses may surround a whole side. The one-bit atoms are
`valid`, `reset`, `parity`, `^data` (reduction XOR on eight bits), `1'b0`
and `1'b1`. A single ! may prefix an atom except ^data. Limit 256 ASCII bytes.

The test replays decoded transfers from industrial simulation at the receiver
boundary with compressed idle gaps. It injects controlled faults and reset.
Antecedent coverage must match every enabled valid sample exactly. Failures
must occur on precisely the violating cycles. Both missed violations and
false alarms fail. A public test returns only the result category. Submit
the current file for a fresh independent run. A separate capture partition
is evaluated outside reward. Raw serial bus timing is outside this contract.
"""


def material(kind, form, create=False):
    require(form in ('write', 'repair') and kind in OBJECTS, 'Unknown serial task')
    proof, design = HOME/(kind+'-gate.json'), HOME/(kind+'-gate-plan.json')
    receipt, plan = read(proof), read(design)
    require(plan['goal'] == kind and sha(design) == receipt['plan_sha256'], 'Changed gate')
    qualify(plan, receipt['jobs'])
    task = f'serial_{kind}_{form}_v1'
    meta = dict(task_id=task, base_task_id=OBJECT[OBJECTS[kind]], goal=kind, condition=form,
                gate_sha256=sha(proof), deliverable='property.sv')
    code = ''
    if form == 'repair':
        from .gate import controls
        code, = [body for key, _, body, _ in controls(kind) if key == 'timing']
    files = {'workspace/property.sv': code, 'task.json': json.dumps(meta, indent=2)+'\n',
             'spec.md': describe(kind, form)}
    deps = dict(plan['dependencies'])
    for path in [proof, design, SIGNALS, Path(__file__).resolve()]:
        deps[str(path.relative_to(ROOT))] = sha(path)
    folder = ROOT/'tasks'/task
    if create:
        (folder/'workspace').mkdir(parents=True)
    for name, text in files.items():
        path = folder/name
        if create:
            with path.open('xb') as f:
                f.write(text.encode())
        require(path.read_bytes() == text.encode(), 'Changed material')
        deps[str(path.relative_to(ROOT))] = sha(path)
    return meta, files, deps, plan


def catalog():
    for kind, domain in OBJECTS.items():
        if not (HOME/(kind+'-gate.json')).is_file():
            continue
        for form in ('write', 'repair'):
            meta, _, _, _ = material(kind, form)
            yield dict(domain=domain, task_id=meta['task_id'], base=meta['base_task_id'], goal=kind,
                       objective_group=kind, start=form, status='qualified', file='property.sv',
                       required_faults=['stretched_valid' if kind == 'pulse' else 'flipped_parity'],
                       gate=meta['gate_sha256'], runtime=RUNNER, verification='sva_replay')


def bind(plan):
    trial, = plan['trials']
    meta, _, deps, z = material(plan['goal'], plan['start_condition'])
    require(plan['runtime'] == RUNNER and trial['task_id'] == meta['task_id'] and plan['feedback'] == 'category'
            and plan['base_task_id'] == meta['base_task_id'] and sha(plan['config']) == z['config_sha256']
            and deps.items() <= plan['source_files'].items() and run_v4.unchanged(plan), 'Changed session')
    return instantiate(plan['goal'], plan['config'], plan['selector_file'])


def run(planfile, trial_id, out, sudo_password=None):
    g = bind(read(planfile))
    active = feedback.adapter(run_v4, None, g.goal, 'category')
    active.graders = lambda key: (g.grade, lambda src, dest: g.grade(src, dest, 'heldout'))
    return active.run(planfile, trial_id, out, sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return check_native_replay_v4.check(folder)
