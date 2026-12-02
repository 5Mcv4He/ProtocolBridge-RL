"""Closed control-bank qualification using the independent grading obligations.

Reuses only the reviewed selector wrapper and industrial executor. This never
selects or scores an arbitrary Agent candidate. Each concrete contract gets a
fresh build, all applicable controls, and the same actual activity projection
used for independent submissions.
"""
import argparse
import json
import tempfile
from pathlib import Path
from .generate import generate
from .control_bank import materialize, sha
from .campaign import run as run_bank
from .grade import SOURCES as GRADE_SOURCES
from .grade_inputs import validate_input, vector_text, expectations
from .grade_tb import render
from .grade_results import simulation_result

HERE = Path(__file__).parent
SOURCES = sorted(set(GRADE_SOURCES + ('instance_controls.py', 'control_bank.py', 'campaign.py')))
AUX_SOURCES = ('task_families/router_v3/toolchain.py',)
ROOT = HERE.parents[1]


def read(p):
    return json.loads(Path(p).read_text())


def save(p, value):
    p = Path(p); tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2)+'\n'); tmp.replace(p)


def build(package, value, out):
    package, out = Path(package), Path(out)
    contract = read(package/'contract.json'); validate_input(contract, value)
    with tempfile.TemporaryDirectory() as tmp:
        expected = generate(contract, Path(tmp)/'expected')
    if expected != read(package/'manifest.json') or any(sha(package/n) != h for n, h in expected['files'].items()):
        raise ValueError('Complete regenerated package required')
    bank = materialize(package, out)
    (out/'tb.sv').write_text(render(len(value['vectors'])))
    (out/'vectors.txt').write_text(vector_text(value))
    (out/'input.json').write_text(json.dumps(value, indent=2)+'\n')
    counts = expectations(value)
    bank.update(schema='ahb-independent-controls-bank-v1', requests=counts['requests'],
                apb_transfers=counts['apb_transfers'], errors=counts['errors'], wait_edges=counts['wait_edges'])
    bank['files'] = {n: sha(out/n) for n in ('bank.sv', 'tb.sv', 'vectors.txt', 'contract.json', 'input.json')}
    bank['sources'] = {n: sha(HERE/n) for n in SOURCES}
    bank['auxiliary_sources'] = {n:sha(ROOT/n) for n in AUX_SOURCES}
    save(out/'bank.json', bank)
    return bank


def audit(package, out):
    package, out = Path(package), Path(out)
    bank = read(out/'bank/bank.json'); value = read(out/'bank/input.json')
    with tempfile.TemporaryDirectory() as tmp:
        expected = build(package, value, Path(tmp)/'bank')
    if expected != bank or any(sha(out/'bank'/n) != h for n, h in bank['files'].items()):
        raise ValueError('Concrete bank, checker, input or sources differ')
    freeze = read(out/'freeze.json')
    if (freeze['sources'] != {n:sha(HERE/n) for n in SOURCES}
            or freeze['package_manifest_sha256'] != sha(package/'manifest.json')
            or freeze['bank_sha256'] != sha(out/'bank/bank.json')
            or freeze['config_sha256'] != sha(out/'config.json')
            or freeze['compile_log_sha256'] != sha(out/'controls/compile.log')):
        raise ValueError('Incomplete or changed actual execution inputs')
    r = read(out/'controls/result.json')
    if r.get('schema') != 'ahb-conversion-controls-v5' or not r.get('all_controls_expected') or r['compile']['exit_code'] != 0:
        raise ValueError('No complete industrial control execution')
    if r['manifest_sha256'] != sha(out/'bank/bank.json') or r['runner_sha256'] != sha(HERE/'campaign.py'):
        raise ValueError('Executed bank or runner changed')
    expected_runs = []
    for row in bank['rows']:
        conditions = ((0,0),(1,0),(2,0),(3,0),(0,1)) if row['positive'] else (
            ((3,0),) if row['fault']==11 else ((2,0),) if row['fault']==7 else ((0,1),) if row['fault']==8 else ((0,0),))
        expected_runs.extend((row, phase, pipeline) for phase, pipeline in conditions)
    if len(r['rows']) != len(expected_runs):
        raise ValueError('Incomplete control obligations')
    checked = []; runtime = None
    for actual, (row, phase, pipeline) in zip(r['rows'], expected_runs):
        label = 'control-%d-reset-%d-pipeline-%d'%(row['index'], phase, pipeline)
        if (actual['label'], actual['name'], actual['source_sha256'], actual['index'], actual['reset_phase'], actual['pipeline']) != (label, row['name'], row['source_sha256'], row['index'], phase, pipeline):
            raise ValueError('Control selection identity differs')
        log = out/'controls'/(label+'.log')
        if sha(log) != actual['log_sha256']:
            raise ValueError('Actual log identity differs')
        # Retain fault-specific rejection checks from the bank classifier as
        # well as the independent arbitrary-candidate result projection.
        from .campaign import classify
        text = log.read_text(errors='replace')
        from task_families.router_v3.toolchain import observed
        identity = observed(text)
        if runtime is not None and runtime != identity:
            raise ValueError('Toolchain changed within controls')
        runtime = identity
        bank_verdict = classify(text, actual['exit_code'], bank, row['index'], phase, pipeline)
        projected = simulation_result(text, actual['exit_code'], value, phase, pipeline)
        if bank_verdict != actual['outcome'] or not bank_verdict['expected'] or projected['reward'] != int(row['positive']):
            raise ValueError('Actual functional evidence does not support control')
        checked.append(dict(name=row['name'], source_sha256=row['source_sha256'], reset_phase=phase,
                            pipeline=pipeline, verdict=projected, log_sha256=sha(log)))
    return dict(schema='ahb-instance-control-audit-v1', all_controls_expected=True, admitted=False,
                task_id=read(package/'contract.json')['task_id'], package_manifest_sha256=sha(package/'manifest.json'),
                bank_sha256=sha(out/'bank/bank.json'), input_sha256=sha(out/'bank/input.json'),
                runner_result_sha256=sha(out/'controls/result.json'), rows=checked,
                observed_toolchain=runtime,
                compile_seconds=r['compile']['wall_seconds'], wall_seconds=r['wall_seconds'])


def run(package, value, config, out):
    out = Path(out); out.mkdir(parents=True, exist_ok=False)
    build(package, value, out/'bank')
    # Preserve exact trusted invocation inputs alongside every concrete run.
    save(out/'config.json', config)
    save(out/'freeze.json', dict(sources={n:sha(HERE/n) for n in SOURCES},
        package_manifest_sha256=sha(Path(package)/'manifest.json'), bank_sha256=sha(out/'bank/bank.json'),
        config_sha256=sha(out/'config.json'),
        environment_entry_sha256=sha(config['eda_env_script'])))
    result = run_bank(out/'bank', config, out/'controls')
    freeze = read(out/'freeze.json')
    freeze['compile_log_sha256'] = sha(out/'controls/compile.log')
    save(out/'freeze.json', freeze)
    if not result.get('all_controls_expected'):
        save(out/'result.json', dict(schema='ahb-instance-controls-v1', all_controls_expected=False, admitted=False))
        return False
    report = audit(package, out)
    freeze = read(out/'freeze.json')
    if freeze['sources'] != {n:sha(HERE/n) for n in SOURCES} or freeze['environment_entry_sha256'] != sha(config['eda_env_script']):
        raise ValueError('Source or environment changed during controls')
    save(out/'result.json', report)
    return True


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('package','input','config','out'):
        p.add_argument('--'+name, required=True)
    a = p.parse_args()
    raise SystemExit(0 if run(a.package, read(a.input), read(a.config), a.out) else 2)
