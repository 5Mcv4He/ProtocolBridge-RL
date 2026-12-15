"""Materialize only verified object/goal pairs. Selectors stay outside the agent workspace."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re

from environment.native_tools import run_v4
from .bank import Grader, ROOT, implementations, read, sha, sources
from .oracle import validate, witness

CAMPAIGN = ROOT/'experiments/activity-v1'
RUNNER = 'task_families.diagnostics_v1.generate'
OBJECTIVES = {
    'detect': 'Make each faulty trace differ from the correct trace. Two faults may look alike.',
    'isolate': 'Make the correct trace and every faulty trace pairwise distinct. Two identical wrong traces cannot diagnose which fault occurred.',
    'shortest_exchange': 'Find a shortest legal sequence exposing rejection of a full exchange. No error may occur on a correct checker. Only the first fault is required.'
}
FAULTS = {
    'ignore_strobe':'Treat every byte as enabled.',
    'reverse':'Enable byte i from strobe bit 3−i, leaving data and masks in place.',
    'w1c_rw':'Replace instead of clearing on all W1C words.',
    'ro_write':'Allow ordinary strobed writes to every bit of read-only words.',
    'reserved_write':'Allow strobed writes to every bit on RW words.',
    'global':'Send the aligned system word address without subtracting the base.',
    'xor4':'Toggle bit 2 of the correct local address.',
    'all_bytes':'Always assert all four byte lanes.',
    'unaligned_local':'Send the exact local byte offset without rounding down.',
    'reject_full_exchange':'Reject a simultaneous pop and push when full.',
    'no_identity_check':'Skip the retired ID comparison.',
    'compare_new_id':'Compare the retired ID with this row’s incoming ID instead of the old head, even for a pop alone.',
    'clear_error_on_idle':'Clear the sticky error on idle, preserving the queue.'
}


def describe(c, goal):
    faults = validate(c, goal)
    if 'depth' in c:
        body = f"""## Drive a depth-{c['depth']} FIFO checker

Use 1–16 cycles of `[op, incoming_id, retired_id]` with IDs in 0–255.
Op 0 idles, 1 pushes, 2 pops, 3 pops the old head and then pushes,
4 resets to empty and clears error. Start empty with error clear.
Unused IDs still drive their pins. A full exchange is legal. Popping empty
(even with a push), retiring the wrong ID or pushing past capacity raises
sticky error and leaves the queue unchanged. Ignore events while in error
until reset. The trace records the error bit after every edge."""
    elif 'base' in c:
        body = f"""## Drive an AHB-Lite to APB4 bridge

Use 1–8 independent writes of `[system_byte_address, number_of_bytes]`.
Sizes are 1, 2 or 4. Align each address to its size. All transferred bytes
must lie in [{c['base']}, {c['base']+c['size']}). Each request completes before
the next one starts. Observe the pair (local word byte address, byte strobe)
at APB Access. Subtract {c['base']} and round down to a multiple of four.
Each transferred byte enables its own little-endian lane in this word.
A byte at offset 1 enables lane 1. No waits or errors are inserted."""
    else:
        table = '\n'.join('| {address} | {access} | 0x{reset:08x} | 0x{write_mask:08x} |'.format(**r)
                          for r in c['registers'])
        body = f"""## Probe an APB4 register bank

Use 1–8 rows of `[byte_address, strobe, write_data]`. Use only the addresses
below, a four-bit strobe (0–15) and 32-bit data. Each write is followed by
a read of that word, with {c['wait_cycles']} wait cycles per transfer.
The trace records each readback. Reset once at the start. State persists
across rows. Strobe bit i enables byte i, starting at the low byte.
Only enabled bits in the writable mask can change. RW replaces them with
data, W1C clears bits written with ones, RO ignores all writes.

| Address | Rule | Reset | Writable mask |
| --- | --- | --- | --- |
{table}"""
    defects = '\n'.join(f'{i}. {FAULTS[f]}' for i,f in enumerate(faults,1))
    return f"""# Design a diagnostic sequence

{OBJECTIVES[goal]}

Replace only `tests.json` with an array of rows using unsigned decimal
JSON integers. Limit the file to 1024 UTF-8 bytes. Supply no executable code.

{body}

## What the driver compares

Each device receives the same sequence. Each faulty device changes only
one rule from the description above.

{defects}

Two legal implementations must agree with an independent event model.
The public test reports a category for your current sequence. Use submit
to deliver it for independent grading. An additional undisclosed fault is
evaluated separately and does not affect your score.
"""


def qualify(plan, gate):
    c = plan['contract']
    k = c['task_id']
    n = len(validate(c,'isolate'))+2
    required = {'split':('public',1,len(witness(c,'isolate'))), 'miss':('terminal',0,1),
                'extra':('heldout',1,2 if 'depth' in c else 1), 'blind':('heldout',0,1)}
    if 'depth' in c:
        required['minimum'] = ('terminal',1,c['depth']+1)
    if plan['sources']!=sources(c) or plan['implementations']!=implementations(c):
        raise ValueError('Source or control mismatch')
    seen=set()
    for r in gate['jobs']:
        name=r['challenge']
        if name not in required:
            raise ValueError('Unexpected or duplicate challenge')
        role, passed, steps = required.pop(name)
        digest = r['evidence_sha256']
        if (r['compile_exit'] or r['simulation_exit'] or r['verification_complete'] is not True
                or r['evaluation_role']!=role or r['reward']!=passed
                or r['category']!=('pass' if passed else 'insufficient_detection')
                or r['goal']!=('shortest_exchange' if name=='minimum' else 'isolate')
                or r['checked']!=steps*(n+int(role=='heldout'))
                or r['grader_sha256']!=sha(Path(__file__).with_name('bank.py'))
                or not re.fullmatch('[a-f0-9]{64}',digest) or digest in seen
                or (name=='split' and (r['detected'],r['distinct_signatures'])!=(n-2,n-1))
                or (name=='miss' and r['detected']>=n-2)):
            raise ValueError('Invalid functional receipt for '+k)
        seen.add(digest)
    if required:
        raise ValueError('Missing qualification jobs')


def material(base, goal):
    selection = CAMPAIGN/'selection.json'
    if [base,goal] not in read(selection)['failure_guided']:
        raise ValueError('Outside qualified cohort')
    freeze = CAMPAIGN/'gates'/(base+'-plan.json')
    proof = CAMPAIGN/'gates'/(base+'.json')
    plan,gate = read(freeze),read(proof)
    c=plan['contract']
    if (gate['plan_sha256']!=sha(freeze) or plan['selection_sha256']!=sha(selection)
            or c!=read(selection)['objects'][base] or goal not in plan['goals']):
        raise ValueError('Mismatched contract or admission')
    qualify(plan,gate)
    meta=dict(task_id='diag_'+goal+'_'+base,base_task_id=base,goal=goal,deliverable='tests.json',
              condition='diagnostics-v1',gate_sha256=sha(proof))
    files={'task.json':json.dumps(meta,indent=2)+'\n','workspace/tests.json':'[]\n','spec.md':describe(c,goal)}
    dependencies={str(f.relative_to(ROOT)):sha(f) for f in (selection,freeze,proof,Path(__file__).resolve(),
                                                           ROOT/'environment/native_tools/run_v4.py')}
    return meta,files,dict(plan['sources'],**dependencies),plan


def create(base, goal):
    meta,files,_,_=material(base,goal)
    folder=ROOT/'tasks'/meta['task_id']
    folder.mkdir()
    (folder/'workspace').mkdir()
    for name,text in files.items():
        (folder/name).write_text(text)


def bind(plan):
    trial, = plan['trials']
    meta,files,deps,receipt = material(plan['base_task_id'],plan['goal'])
    secret=Path(plan['selector_file'])
    if (plan['runtime']!=RUNNER or trial['task_id']!=meta['task_id']
            or sha(secret)!=receipt['reserved_commitment'] or sha(plan['config'])!=receipt['config_sha256']):
        raise ValueError('Deployment mismatch')
    folder=ROOT/'tasks'/meta['task_id']
    for name,text in files.items():
        f=folder/name
        if f.read_bytes()!=text.encode():
            raise ValueError('Changed task')
        deps[str(f.relative_to(ROOT))]=sha(f)
    if not deps.items()<=plan['source_files'].items() or not run_v4.unchanged(plan):
        raise ValueError('Changed dependencies')
    return Grader(receipt['contract'],plan['goal'],plan['config'],read(secret)['bit'])


def run(planfile,trial_id,out,sudo_password=None):
    plan=read(planfile)
    grader=bind(plan)
    spec=spec_from_file_location('environment.native_tools.diagnostic',run_v4.__file__)
    instance=module_from_spec(spec)
    spec.loader.exec_module(instance)
    instance.graders=lambda key:(grader.grade,lambda source,dest:grader.grade(source,dest,'heldout'))
    return instance.run(planfile,trial_id,out,sudo_password)
