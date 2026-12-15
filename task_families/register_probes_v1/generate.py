"""Produce verification deliverables from an admitted APB fault bank."""
from importlib.util import spec_from_file_location, module_from_spec
import json
from pathlib import Path

from environment.native_tools import run_v4
from .bank import ROOT, sha, read, Grader, DEPENDENCIES, ORIGINAL, ALTERNATE
from .oracle import GOALS, ROLES, DEVICES, parse, audit

BASE = 'apb_register_r2_high_mixed_wait0_v1'
GATE = 'experiments/semantic-calibration-v1/probe-gate.json'
SOURCES = (*DEPENDENCIES, 'task_families/register_probes_v1/generate.py',
           *('tasks/sc1_'+name+'_v1/workspace/bridge.sv' for name in DEVICES[2:]))
OBJECTIVES = {
    'detect': 'For **each** faulty device its signature must differ from the correct signature.',
    'isolate': 'All five signatures (correct and four faulty) must be **pairwise distinct**. '
               'If two faults give the same wrong result you have detected trouble but cannot diagnose which fault occurred.'
}
SPEC = """# Design a bounded APB diagnostic test

An APB4 register bank can complete every transfer on time and still update the
wrong bits. Choose **one or two** probes. A trusted driver applies each probe
to every implementation and compares the complete readbacks. @OBJECTIVE@

## Deliver only `tests.json`

Replace the empty array with an array of one or two four-integer arrays.
Each row is `[RW_strobe, RW_data, W1C_strobe, W1C_data]`. Use unsigned decimal
JSON integers. Strobes range from 0 to 15 and data from 0 to 4294967295.
No comments, extra fields or code. Limit the file to 512 UTF-8 bytes.

Each probe starts from reset. It writes both words once and then reads both
words once, with no intervening writes. The two words are independent.
The signature is the ordered sequence of (RW readback, W1C readback) pairs,
one pair per probe. A second probe starts afresh.

| Word | Byte address | Reset | Writable bits | Write operation |
| --- | --- | --- | --- | --- |
| RW | `0xffffffe0` | `0xa5a55a5a` | `0xa50000a5` | Replace with data |
| W1C | `0xffffffe8` | `0xffffffff` | `0x01010101` | Ones clear, zeros preserve |

Bit i of the strobe enables byte i, with byte 0 at bits 7 through 0.
Only enabled writable bits can change. For example strobe 2 on RW selects
a byte with no writable bits. A write using that strobe cannot change a
correct RW word. Everything else retains its previous value.

## Faults you must expose

1. RW uses the W1C write operation.
2. W1C uses the RW write operation.
3. RW strobe bit i selects byte 3−i. Data and writable masks stay in place.
4. Faults 1 and 3 occur together.

Each fault affects only the stated rule. The driver checks both correct
implementations, the four faulty implementations and actual completed transfers.
Public test reports pass, insufficient detection or invalid submission. Independent
grading reruns the submitted probes after submit. The private evaluator and
implementation sources cannot be modified.
"""


def material(goal):
    if goal not in GOALS:
        raise ValueError('Unknown task')
    task_id = 'sc1_'+goal+'_v1'
    record = read(ROOT/GATE)
    if (record['schema'] != 'apb-probes-qualification-v1'
            or record['dependencies'] != {f:sha(ROOT/f) for f in SOURCES}
            or record['legal_sources'] != [ORIGINAL,ALTERNATE]):
        raise ValueError('Source provenance mismatch')
    required = {('isolation',r): (5,4) for r in ROLES}
    required.update({('collision','public'):(4,4), ('unobserved','terminal'):(1,0)})
    if len(required) != len(record['jobs']):
        raise ValueError('Incomplete acceptance')
    for row in record['jobs']:
        expected = required.pop((row['challenge'],row['role']))
        if (row['compile_exit'] or row['simulation_exit'] or not row['verification_complete']
                or row['checked'] not in (24,48) or (row['distinct_signatures'],row['detected']) != expected
                or row['detect'] != int(expected[1]==4) or row['isolate'] != int(expected[0]==5)):
            raise ValueError('Missing functional witness')
    meta = dict(task_id=task_id, base_task_id=BASE, deliverable='tests.json',
                condition='apb-probes-v1', goal=goal, gate_sha256=sha(ROOT/GATE))
    return { 'task.json':json.dumps(meta,indent=2)+'\n', 'workspace/tests.json':'[]\n',
             'spec.md':SPEC.replace('@OBJECTIVE@',OBJECTIVES[goal]) }


def create(goal):
    contents = material(goal)
    folder = ROOT/'tasks'/json.loads(contents['task.json'])['task_id']
    folder.mkdir(exist_ok=False)
    (folder/'workspace').mkdir()
    for name, text in contents.items():
        (folder/name).write_text(text)


def bind(plan):
    trial, = plan['trials']
    goal = plan['probe_goal']
    files = material(goal)
    task = json.loads(files['task.json'])
    directory = ROOT/'tasks'/task['task_id']
    gate = read(ROOT/GATE)
    expected = set(SOURCES) | {GATE,'environment/native_tools/run_v4.py'}
    for name,text in files.items():
        file = directory/name
        if file.read_bytes() != text.encode():
            raise ValueError('Changed material')
        expected.add(str(file.relative_to(ROOT)))
    if (trial['task_id'] != task['task_id'] or not expected <= set(plan['source_files'])
            or not run_v4.unchanged(plan) or sha(plan['config']) != gate['config_sha256']):
        raise ValueError('Unexpected deployment or dependency')
    return Grader(goal,plan['config'])


def run(planfile, trial_id, out, sudo_password=None):
    plan = read(planfile)
    grader = bind(plan)
    spec = spec_from_file_location('environment.native_tools.apb_probes',run_v4.__file__)
    instance = module_from_spec(spec)
    spec.loader.exec_module(instance)

    def dispatch(key):
        if key != plan['trials'][0]['task_id']:
            raise ValueError('Unexpected task')
        return grader.grade, lambda source, dest: grader.grade(source,dest,'heldout')

    instance.graders = dispatch
    return instance.run(planfile,trial_id,out,sudo_password)
