"""Replay the trusted signal acquisition. Do not expose monitor logs or private vectors."""
from hashlib import sha256
import json
import re

from environment.ahb_banked_admission_v1 import archive_check
from task_families.diagnostics_v3.pool import ROOT, read, require, sha
from verification_resources.spmi_capture_v1.decode import decode
from verification_resources.uart_active_v1.bank import DIR, JOB
from verification_resources.uart_parity_v1.capture import render, audit

ROLES = ('public', 'terminal', 'heldout')
SP = 'verification_resources/spmi_capture_v1/'


def token(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def check(out, module, files):
    root = out/'evidence'
    request = read(root/'request.json')
    require(archive_check(out) == {str(f.relative_to(root)) for f in root.rglob('*') if f.is_file()}
            and read(out/'job.json')['exit_code'] == 0 and request == read(out/'deployment.json')['request']
            and request['module'] == module and request['args'] == []
            and request['files'] == {name: sha(root/name) for name in files}
            and all(sha(ROOT/n) == sha(root/n) for n in files if n.endswith('.py')), 'Unverified capture')
    run = read(root/'grade/run.json')
    log = (root/'grade/simulation.log').read_text()
    versions = re.findall(r'Compiler version (\S+); Runtime version (\S+);', log)
    require(versions == [('O-2018.09-SP2_Full64',)*2] and run['compile_exit'] == run['simulation_exit'] == 0,
            'Unqualified capture toolchain')
    return root, dict(**run, archive=sha(out/'evidence.tgz'), vcs=versions[0][0])


def acquire(paths):
    banks = {'uart': {}, 'spmi': {}}
    summary = {}
    for role in ROLES:
        path = paths[role]
        root, run = check(path, JOB, ['environment/durable_job.py', DIR+'job.py', DIR+'tb.sv',
                                     'candidate.json', 'config.json'])
        require((root/DIR/'tb.sv').read_bytes() == render(), 'Changed receiver')
        gap = read(root/'config.json')['gap']
        frames = audit((root/'candidate.json').read_bytes(), gap, (root/'grade/simulation.log').read_text())
        periods = [b[0]-a[0] for a, b in zip(frames, frames[1:])]
        banks['uart'][role] = dict(evidence=run['archive'], frames=frames)
        summary[role] = dict(**run, periods=periods, gap=gap, frames=len(frames), samples=11*len(frames))
    require(len(set(r['gap'] for r in summary.values())) == 3, 'Missing UART gap contrast')
    root, run = check(paths['spmi'], 'verification_resources.spmi_capture_v1.job',
                      ['environment/durable_job.py', SP+'job.py', 'pins.sv', 'config.json'])
    require(sha(root/'pins.sv') == sha(ROOT/SP/'pins.sv'), 'Changed passive monitor')
    transfers = decode(root/'grade')
    # One campaign, disjoint write transactions per role. No unseen-device claim.
    for i, role in enumerate(ROLES):
        subset = transfers[i::3]
        frames = [f for transaction in subset for f in transaction][:32]
        require(len(frames) == 32, 'Too few payloads')
        banks['spmi'][role] = dict(frames=frames, evidence=token([run['archive'], frames]))
    summary['spmi'] = dict(**run, writes=len(transfers), payloads=sum(map(len, transfers)),
                           frames_per_role=32, split='interleaved writes, one campaign')
    deps = {n: sha(ROOT/n) for n in [SP+'decode.py', SP+'pins.sv', SP+'job.py',
            'verification_resources/uart_parity_v1/capture.py', DIR+'job.py', DIR+'tb.sv', DIR+'bank.py',
            'task_families/serial_assertions_v1/captures.py', 'environment/ahb_banked_admission_v1.py']}
    return banks, dict(sources=deps, captures=summary, banks_sha256=token(banks))
