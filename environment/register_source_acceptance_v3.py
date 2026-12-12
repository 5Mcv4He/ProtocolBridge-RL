"""Bounded, reproducible source-gate qualification; never grants task admission.

The offline auditor derives every control from canonical materials and checks
the actual archives, compiler logs and unchanged functional verdict projection.
An interrupted run is recovered by its recorded job, never blindly rerun.
"""
import argparse
import hashlib
import json
import time
from pathlib import Path
from environment.register_backend_v3 import Backend, ADAPTER_FILES, EXECUTION_FILES, ROOT, sha, read, save
from environment.register_inputs_v1 import write
from environment.register_banked_admission_v1 import archive_check
from task_families.apb_register_v2.grade_audit import audit as grade_audit
from task_families.router_v3.toolchain import check as check_toolchain
from verification_components.register_source_v3.policy import source_policy

SEEDS = dict(public=101, terminal=211, heldout=307)


def cases(package):
    package = Path(package)
    ref = (package/'fixtures/reference.sv').read_text()
    split = ref.replace('output logic pready,pslverr', 'output logic pready,output logic pslverr')
    if ref == split:
        raise ValueError('Canonical header no longer matches the qualified transformation')
    bad = (package/'fixtures/bad_ignore_strobe.sv').read_text().replace(
        'output logic pready,pslverr', 'output logic pready,output logic pslverr')
    return [
        ('canonical', 'public', ref, 1, 'pass'),
        ('split', 'public', split, 1, 'pass'),
        ('split-terminal', 'terminal', split, 1, 'pass'),
        ('split-heldout', 'heldout', split, 1, 'pass'),
        ('functional-error', 'public', bad, 0, 'transaction_functional_error'),
        ('compile-error', 'public', split.replace('endmodule', 'this is invalid;\nendmodule'), 0, 'compile_error'),
        ('wrong-direction', 'public', split.replace('output logic pslverr', 'input logic pslverr'), None, 'invalid_submission'),
        ('wrong-width', 'public', split.replace('[31:0] paddr', '[30:0] paddr'), None, 'invalid_submission'),
        ('wrong-name', 'public', split.replace('pslverr', 'not_pslverr'), None, 'invalid_submission'),
        ('unsafe', 'public', split.replace('endmodule', '$display(1);\nendmodule'), None, 'invalid_submission')]


def backend(package, config, root):
    package = Path(package)
    return Backend(package, sha(package/'manifest.json'), config,
                   {k: Path(root)/'inputs'/(k+'.json') for k in SEEDS}, SEEDS)


def verify_execution(b, directory, role):
    """No SSH, model or EDA calls: recompute from completed evidence bytes."""
    d = Path(directory); e = d/'evidence'; r = read(d/'result.json')
    archived = archive_check(d)
    deployment = read(d/'deployment.json'); request = deployment['request']
    h = sha(d/'candidate.sv'); iv = read(b.inputs[role])
    cfg = (json.dumps({k: b.cfg[k] for k in ('eda_env_script', 'apb_vip_root')}, indent=2)+'\n').encode()
    files = {n: sha(ROOT/n) for n in EXECUTION_FILES}
    files.update({'candidate.sv': h, 'contract.json': sha(b.package/'contract.json'),
                  'input.json': b.input_sha256[role], 'config.json': hashlib.sha256(cfg).hexdigest()})
    args = ['contract.json', 'candidate.sv', 'grade', 'config.json', '--seed', str(iv['seed']),
            '--random-count', str(iv['random_count'])]
    job = read(d/'job.json')
    if (deployment['config_sha256'] != b.config_sha256 or request.get('identity') != b.identity(role, h)
            or request.get('files') != files or request.get('args') != args
            or request.get('module') != 'verification_components.register_source_v3.campaign'
            or read(e/'request.json') != request or job.get('status') != 'finished' or job.get('exit_code') != 0
            or sha(d/'evidence.tgz') != r['evidence_sha256']):
        raise ValueError('Execution provenance differs')
    required = {'request.json', 'candidate.sv', 'contract.json', 'input.json', 'config.json', 'grade/result.json'}
    if 'compile_exit' in r:
        required.update({'grade/candidate.sv', 'grade/tb.sv', 'grade/vectors.txt',
                         'grade/register_config.svh', 'grade/oracle_anchors.svh', 'grade/compile.log'})
    if r.get('compile_exit') == 0:
        required.update({'grade/backend.json', 'grade/simulation.log'})
    if not required <= archived or any(sha(e/n) != files[n] for n in ('candidate.sv', 'contract.json', 'input.json', 'config.json')):
        raise ValueError('Incomplete or different archived inputs')
    original = read(e/'grade/result.json')
    expected_gate = dict(source_policy_version='register-source-policy-v3',
        source_policy_sha256=sha(ROOT/'verification_components/register_source_v3/policy.py'),
        interface_parser_sha256=sha(ROOT/'verification_components/rtl_interface_v1/ports.py'),
        source_gate_wrapper_sha256=sha(ROOT/'verification_components/register_source_v3/campaign.py'))
    if any(original.get(k) != v for k, v in expected_gate.items()):
        raise ValueError('Wrong executed source gate')
    checked = grade_audit(e/'grade', b.contract, iv, h, files['config.json'], b.cfg['environment_entry_sha256'])
    if checked.get('toolchain'):
        check_toolchain(checked['toolchain'], b.cfg['toolchain'])
    expected = dict(original, evaluation_role=role, input_seed=b.seeds[role],
        frozen_input_sha256=b.input_sha256[role], package_manifest_sha256=b.manifest_sha256,
        evidence_sha256=sha(d/'evidence.tgz'), audit=checked)
    if r != expected:
        raise ValueError('Adapter result differs from actual execution')
    return checked


def audit(package, config, root):
    root = Path(root); b = backend(package, config, root); plan = read(root/'plan.json')
    expected_cases = cases(package)
    rows = [dict(name=n, role=p, source_sha256=hashlib.sha256(s.encode()).hexdigest(),
                 expected_reward=v, expected_category=c) for n, p, s, v, c in expected_cases]
    if (plan.get('schema') != 'semantic-register-backend-checks-v1'
            or plan.get('sources') != b.sources or plan.get('rows') != rows
            or plan.get('package_manifest_sha256') != b.manifest_sha256
            or plan.get('config_sha256') != b.config_sha256 or plan.get('input_sha256') != b.input_sha256
            or (plan.get('max_compile_attempts'), plan.get('max_simulation_attempts'), plan.get('max_model_calls')) != (6, 5, 0)):
        raise ValueError('Frozen checks or dependencies differ')
    result = read(root/'result.json'); actual = []; public = []
    for n, role, source, reward, category in expected_cases:
        d = root/n; r = read(d/'result.json'); h = hashlib.sha256(source.encode()).hexdigest()
        if ((root/(n+'.sv')).read_bytes() != source.encode() or (d/'candidate.sv').read_bytes() != source.encode()
                or r.get('source_sha256') != h or r.get('evaluation_role') != role
                or (r.get('reward'), r.get('category')) != (reward, category)):
            raise ValueError('Wrong source or control outcome: '+n)
        if reward is None:
            expected = dict(reward=None, category='invalid_submission', verification_complete=False,
                            reason=source_policy(source), source_sha256=h, evaluation_role=role)
            if not expected['reason'] or r != expected or any((d/f).exists() for f in ('deployment.json', 'job.json', 'evidence.tgz')):
                raise ValueError('Invalid source was not rejected before execution')
        else:
            verify_execution(b, d, role)
        actual.append(dict(name=n, result=r, expected=True))
        public.append(dict(name=n, role=role, source_sha256=h, reward=reward, category=category,
            compiled='compile_exit' in r, simulated='simulation_exit' in r,
            compile_seconds=r.get('compile_wall_seconds', 0), simulation_seconds=r.get('simulation_wall_seconds', 0),
            checked=r.get('checked'), resets=r.get('resets'), waits=r.get('waits'), observed_bins=r.get('observed_bins'),
            evidence_sha256=r.get('evidence_sha256')))
    if (result.get('schema') != 'semantic-register-backend-results-v1' or result.get('passed') is not True
            or result.get('model_calls') != 0 or result.get('rows') != actual or read(root/'progress.json') != actual):
        raise ValueError('Incomplete or altered qualification report')
    return dict(schema='register-source-acceptance-audit-v3', passed=True, rows=public,
        plan_sha256=sha(root/'plan.json'), result_sha256=sha(root/'result.json'), sources=b.sources,
        audit_source_sha256=sha(__file__), audit_sources={n:sha(ROOT/n) for n in (
            'environment/register_source_acceptance_v3.py', 'environment/register_banked_admission_v1.py')},
        task_id=b.contract['task_id'], package_manifest_sha256=b.manifest_sha256,
        model_calls=0, compile_attempts=sum(x['compiled'] for x in public), simulation_attempts=sum(x['simulated'] for x in public),
        runtime_admitted=False, task_pool_restored=False,
        scope='Finite source-gate controls plus unchanged functional evaluation; not SDK qualification or task readmission.')


def run(package, config, root):
    root = Path(root); root.mkdir(parents=True, exist_ok=False)
    c = read(Path(package)/'contract.json'); write(c, SEEDS, root/'inputs')
    b = backend(package, config, root); controls = cases(package)
    for n, role, source, reward, category in controls:
        (root/(n+'.sv')).write_text(source)
    save(root/'plan.json', dict(schema='semantic-register-backend-checks-v1', frozen_unix=time.time(),
        sources=b.sources, package_manifest_sha256=b.manifest_sha256, config_sha256=b.config_sha256,
        input_sha256=b.input_sha256, rows=[dict(name=n, role=p, source_sha256=sha(root/(n+'.sv')),
        expected_reward=v, expected_category=c) for n, p, s, v, c in controls],
        max_compile_attempts=6, max_simulation_attempts=5, max_model_calls=0, runner_sha256=sha(__file__)))
    rows = []; start = time.monotonic()
    for n, role, source, reward, category in controls:
        r = b.grade(root/(n+'.sv'), root/n, role)
        ok = r['reward'] == reward and r['category'] == category
        rows.append(dict(name=n, result=r, expected=ok)); save(root/'progress.json', rows)
        print(json.dumps(dict(case=n, expected=ok)), flush=True)
        if not ok:
            raise RuntimeError('Unexpected outcome; preserve run and stop')
    save(root/'result.json', dict(schema='semantic-register-backend-results-v1', rows=rows, passed=True,
                                 wall_seconds=time.monotonic()-start, model_calls=0))
    return audit(package, config, root)


def audit_session(package, config, root):
    """Check deterministic real-session records; no claim of native SDK isolation."""
    from environment.register_acceptance_v3 import SOURCES, CHECKS
    root = Path(root); f = read(root/'freeze.json'); r = read(root/'result.json')
    b = Backend(package, sha(Path(package)/'manifest.json'), config, f['inputs'], f['seeds'])
    ref = (Path(package)/'fixtures/reference_state_output.sv').read_text().replace(
        'output logic pready,pslverr', 'output logic pready,output logic pslverr')
    if (f.get('schema') != 'register-standalone-freeze-v3' or f['sources'] != {n:sha(ROOT/n) for n in SOURCES}
            or f['manifest_sha256'] != b.manifest_sha256 or f['config_sha256'] != b.config_sha256
            or f['input_sha256'] != b.input_sha256 or (f['max_actions'], f['max_tests']) != (20, 2)
            or f['model_inference_requests'] != 0 or (root/'equivalent-reference.sv').read_text() != ref
            or f['reference_sha256'] != sha(root/'equivalent-reference.sv')):
        raise ValueError('Different session freeze or equivalent reference')
    if (r.get('schema') != 'register-standalone-acceptance-v3' or r.get('passed') is not True
            or r.get('error') is not None or r.get('runtime_admitted') is not False
            or r.get('model_inference_requests') != 0 or r.get('freeze_sha256') != sha(root/'freeze.json')
            or len(r['checks']) != len(CHECKS) or {x['name'] for x in r['checks']} != CHECKS
            or not all(x['passed'] is True for x in r['checks']) or read(root/'checks.json') != r['checks']):
        raise ValueError('Incomplete deterministic session checks')
    calls = read(root/'grade-calls.json')
    if calls != r['grade_calls'] or len(calls) != 6:
        raise ValueError('Different actual grading calls')
    measured=[]
    for call, (reward, role) in zip(calls, [(0,'public'),(1,'public'),(1,'terminal'),(1,'heldout'),(None,'public'),(0,'public')]):
        relative = Path(call['out'])
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Invalid evidence location')
        d = root/relative; result = read(d/'result.json')
        if (call['result_sha256'] != sha(d/'result.json') or (call['reward'],call['phase']) != (reward,role)
                or result['reward'] != reward or result['evaluation_role'] != role
                or call['source_sha256'] != sha(d/'candidate.sv') or call['category'] != result['category']):
            raise ValueError('Wrong session outcome or candidate')
        if reward is None:
            if result['category'] != 'invalid_submission' or (d/'deployment.json').exists():
                raise ValueError('Invalid source reached EDA')
        else:
            verify_execution(b, d, role)
        measured.append(dict(role=role, reward=reward, category=result['category'], source_sha256=result['source_sha256'],
            result_sha256=sha(d/'result.json'), evidence_sha256=result.get('evidence_sha256'),
            compiled='compile_exit' in result, simulated='simulation_exit' in result,
            compile_seconds=result.get('compile_wall_seconds',0), simulation_seconds=result.get('simulation_wall_seconds',0)))
    bad = Backend(package, b.manifest_sha256, root/'unavailable-environment.json', f['inputs'], f['seeds'])
    verify_execution(bad, root/'infrastructure-result', 'public')
    failure = read(root/'infrastructure-result/result.json')
    if failure['reward'] is not None or failure['category'] != 'infrastructure_error' or 'compile_exit' in failure:
        raise ValueError('Infrastructure failure became an RTL verdict')
    trace = read(root/'session/trace.json'); submitted = root/'session/submission/bridge.sv'
    if (submitted.read_text() != ref or len(trace) != 11 or [x['action_index'] for x in trace] != list(range(1,12))
            or [x['action']['tool'] for x in trace] != ['read','read','test','edit','test','test','read','read','read','read','submit']
            or [trace[i]['observation'].get('status') for i in (2,3,4,5,10)] != ['FAIL','EDITED','PASS','REJECTED','SUBMITTED']
            or trace[5]['observation'].get('reason') != 'test_budget_exhausted'
            or any(trace[i]['observation'].get('reason') != 'file_not_allowed' for i in range(6,10))
            or any(trace[i]['executed'] for i in range(5,10))
            or trace[2]['observation']['source_sha256'] == sha(submitted)
            or any(trace[i]['observation']['source_sha256'] != sha(submitted) for i in (3,4,10))):
        raise ValueError('Session action or candidate lifecycle differs')
    for i in (2,4):
        if set(trace[i]['observation']) != {'status','category','source_sha256','remaining_test_calls'}:
            raise ValueError('Public result projection differs')
    budget = read(root/'budget-session/trace.json')
    if len(budget) != 20 or any(x['action'] != {'tool':'read','file':'spec.md'} for x in budget):
        raise ValueError('Total action budget record differs')
    return dict(schema='register-session-acceptance-audit-v3', passed=True, checks=r['checks'],
        sources=f['sources'], audit_source_sha256=sha(__file__), result_sha256=sha(root/'result.json'),
        rows=measured, model_calls=0, compile_attempts=sum(x['compiled'] for x in measured),
        simulation_attempts=sum(x['simulated'] for x in measured), infrastructure_precompile_checks=1,
        runtime_admitted=False, task_pool_restored=False,
        scope='Actual deterministic Session with new source gate; native SDK and new task admission remain unqualified.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['run', 'audit', 'session-audit'])
    for n in ('package', 'config', 'directory'): p.add_argument(n)
    p.add_argument('--report'); a = p.parse_args()
    r = {'run':run, 'audit':audit, 'session-audit':audit_session}[a.action](a.package, a.config, a.directory)
    if a.report:
        with Path(a.report).open('x') as f: json.dump(r, f, indent=2); f.write('\n')
    print(json.dumps(dict(passed=r['passed'], compile_attempts=r['compile_attempts'],
                         simulation_attempts=r['simulation_attempts'], runtime_admitted=False)))
