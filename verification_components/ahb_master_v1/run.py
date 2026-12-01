"""Bounded qualification of the active AHB VIP role, never a task reward.

Run on the licensed Linux EDA host. Configuration is private deployment data.
Each invocation creates a fresh directory; no binary or result cache is used.
"""
import argparse
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import time
from pathlib import Path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def classify(log, rc, fault):
    if type(fault) is not int or fault not in range(4):
        raise ValueError('Expected a declared control index')
    unknown = dict(status='ENV_ERROR', qualified=False)
    if rc or 'PB_INFRA' in log or 'PB_AHB_ROLE_TIMEOUT' in log:
        return unknown
    # Require the complete UVM summary, even for an expected failing control.
    errors = re.findall(r'^UVM_ERROR\s*:\s*(\d+)\s*$', log, re.M)
    fatals = re.findall(r'^UVM_FATAL\s*:\s*(\d+)\s*$', log, re.M)
    if len(errors) != 1 or len(fatals) != 1 or int(fatals[0]):
        return unknown
    reports = re.findall(r'^UVM_ERROR[^\n]*\[(PB_FUNCTION|PB_TIMING)\]', log, re.M)
    if fault:
        expected = 'PB_TIMING' if fault == 2 else 'PB_FUNCTION'
        if reports == [expected] and int(errors[0]) == 1:
            return dict(status='EXPECTED_REJECTION', qualified=True, category=expected)
        return dict(status='CONTROL_MISSED_OR_WRONG_FAILURE', qualified=False)
    done = re.findall(r'^PB_AHB_ROLE_DONE accepted=(\d+) completed=(\d+) waits=(\d+)$', log, re.M)
    if int(errors[0]) or reports or done != [('6', '6', '12')]:
        return dict(status='POSITIVE_INCOMPLETE_OR_FAILED', qualified=False)
    return dict(status='PASS', qualified=True, accepted=6, completed=6, wait_edges=12)


def run(config, output):
    if set(config) != {'eda_env_script', 'vip_ahb_setup_root'}:
        raise ValueError('Exact deployment configuration required')
    env = Path(config['eda_env_script']).resolve(strict=True)
    vip = Path(config['vip_ahb_setup_root']).resolve(strict=True)
    for name in ('include/sverilog', 'src/sverilog/vcs'):
        if not (vip / name).is_dir():
            raise ValueError('AHB setup include/source directory missing')
    out = Path(output).resolve()
    if shutil.disk_usage(out.parent).free < 4 * 1024 ** 3:
        raise RuntimeError('Less than 4 GiB free; qualification not started')
    out.mkdir(exist_ok=False)
    source = Path(__file__).with_name('probe.sv')
    shutil.copyfile(str(source), str(out / 'probe.sv'))
    result = dict(schema='ahb-master-role-qualification-v1', source_sha256=sha(source),
                  runner_sha256=sha(__file__), config_sha256=hashlib.sha256(
                      json.dumps(config, sort_keys=True).encode()).hexdigest(),
                  rows=[], task_admission=False)
    start = time.monotonic()

    def save():
        result['wall_seconds'] = time.monotonic() - start
        tmp = out / 'result.tmp'
        tmp.write_text(json.dumps(result, indent=2) + '\n')
        tmp.replace(out / 'result.json')

    def execute(name, argv, limit):
        cmd = 'source ' + shlex.quote(str(env)) + ' || exit 125; ulimit -v 4194304; exec '
        cmd += ' '.join(shlex.quote(s) for s in ['timeout', '-k', '10', str(limit)] + argv)
        t = time.monotonic()
        with (out / (name + '.log')).open('wb') as log:
            try:
                p = subprocess.run(['/bin/bash', '-lc', cmd], cwd=str(out), stdout=log,
                                   stderr=subprocess.STDOUT, timeout=limit + 20)
                rc = p.returncode
            except subprocess.TimeoutExpired:
                rc = 124
        return rc, time.monotonic() - t, (out / (name + '.log')).read_text(errors='replace')

    args = ['vcs', '-full64', '-sverilog', '-ntb_opts', 'uvm', '-timescale=1ns/1ps',
            '+define+UVM_DISABLE_AUTO_ITEM_RECORDING', '+define+UVM_PACKER_MAX_BYTES=1500000']
    args += ['+incdir+' + str(vip / name) for name in ('include/sverilog', 'src/sverilog/vcs')]
    args += [str(out / 'probe.sv'), '-top', 'tb', '-o', 'simv']
    save()
    rc, elapsed, _ = execute('compile', args, 600)
    result['compile'] = dict(exit_code=rc, wall_seconds=elapsed)
    save()
    if rc:
        return result
    result['binary_sha256'] = sha(out / 'simv')
    for fault in range(4):
        if sha(out / 'probe.sv') != result['source_sha256'] or sha(out / 'simv') != result['binary_sha256']:
            raise RuntimeError('Source or binary changed during qualification')
        rc, elapsed, log = execute('fault-' + str(fault), [str(out / 'simv'),
                                  '+UVM_VERBOSITY=UVM_LOW', '+UVM_MAX_QUIT_COUNT=1',
                                  '+fault=' + str(fault)], 120)
        row = dict(fault=fault, exit_code=rc, wall_seconds=elapsed, log_sha256=sha(out / ('fault-%d.log' % fault)))
        row.update(classify(log, rc, fault))
        result['rows'].append(row)
        save()
        if not row['qualified']:
            break
    result['qualified'] = len(result['rows']) == 4 and all(r['qualified'] for r in result['rows'])
    save()
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config', required=True)
    p.add_argument('--out', required=True)
    a = p.parse_args()
    r = run(json.loads(Path(a.config).read_text()), a.out)
    print(json.dumps(r))
    return 0 if r.get('qualified') else 2


if __name__ == '__main__':
    raise SystemExit(main())
