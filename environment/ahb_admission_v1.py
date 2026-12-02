"""Layered finite-AHB admission; no inherited router/register task verdicts."""
import argparse
from pathlib import Path
from environment.ahb_acceptance_v1 import SOURCES as SESSION_SOURCES, CHECKS
from environment.ahb_backend_v1 import Backend, ROOT, read, sha
from task_families.ahb_to_apb_v1.grade_audit import audit as grade_audit
from task_families.ahb_to_apb_v1.instance_controls import audit as controls_audit, SOURCES as CONTROL_SOURCES, AUX_SOURCES
from task_families.router_v3.toolchain import check as check_toolchain

NATIVE_FILES = ['environment/native_tools/'+n for n in (
    'acceptance_v5.py','worker_v5.py','tools_v5.mjs','launch_v5.sh',
    'controller.py','controller_v2.py','controller_v3.py')] + [
    'environment/package_session.py','environment/artifact_task/session_v4.py']
RECEIPT_SOURCES = sorted(set(SESSION_SOURCES+NATIVE_FILES+
    ['task_families/ahb_to_apb_v1/'+n for n in CONTROL_SOURCES]+list(AUX_SOURCES)+[
        'environment/ahb_admission_v1.py']))


def write_new(path, value):
    import json
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x') as f:json.dump(value,f,indent=2);f.write('\n')


def source_match(rows, required):
    normalized={}
    for name,h in rows.items():
        p=Path(name)
        if p.is_absolute():p=p.relative_to(ROOT)
        if '..' in p.parts or str(p) in normalized:raise ValueError('Invalid source inventory')
        normalized[str(p)]=h
    if set(normalized)!=set(required) or any(sha(ROOT/n)!=h for n,h in normalized.items()):
        raise ValueError('Incomplete or changed qualification sources')


def qualify(native, standalone, grading, package, config, out):
    native,standalone,grading,package=map(lambda p:Path(p).resolve(),(native,standalone,grading,package))
    r=read(standalone/'result.json');f=read(standalone/'freeze.json')
    if (r.get('schema')!='ahb-adapter-session-acceptance-v1' or r.get('passed') is not True
            or r['model_inference_requests']!=0 or r['freeze_sha256']!=sha(standalone/'freeze.json')
            or f['package_manifest_sha256']!=sha(package/'manifest.json') or f['config_sha256']!=sha(config)):
        raise ValueError('No matching actual Session acceptance')
    if len(r['checks'])!=len(CHECKS) or {x['name'] for x in r['checks']}!=CHECKS or not all(x['passed'] is True for x in r['checks']):
        raise ValueError('Missing Session obligations')
    source_match(f['sources'],SESSION_SOURCES);source_match(read(native/'sources.json'),NATIVE_FILES)
    nr=read(native/'results.json')
    if ([x['label'] for x in nr]!=['permissions','total_budget']
            or not all(x['passed'] is True and x['model_inference_requests']==0 for x in nr)
            or [(x['actions'],x['tests'],x['raw_calls'],x['grader_calls']) for x in nr]!=[(12,2,13,2),(20,0,25,0)]):
        raise ValueError('Native qualification outside reused scope')
    backend=Backend(package,f['package_manifest_sha256'],config,f['inputs'],f['seeds'])
    if backend.input_sha256!=f['input_sha256']:raise ValueError('Session input identity changed')
    calls=r['grade_calls']
    if len(calls)!=4 or calls!=read(standalone/'grade-calls.json'):raise ValueError('Actual grade call inventory differs')
    for call,(reward,role) in zip(calls,[(0,'public'),(1,'public'),(1,'terminal'),(1,'heldout')]):
        d=standalone/call['out'];g=read(d/'result.json');e=d/'evidence';original=read(e/'grade/result.json')
        if (call['reward'],call['phase'])!=(reward,role) or sha(d/'result.json')!=call['result_sha256']:
            raise ValueError('Call and result differ')
        if (g['reward']!=reward or g['evaluation_role']!=role or g['source_sha256']!=call['source_sha256']
                or sha(d/'evidence.tgz')!=g['evidence_sha256'] or read(d/'job.json').get('exit_code')!=0
                or read(e/'request.json')!=read(d/'deployment.json')['request']
                or read(e/'input.json')!=read(backend.inputs[role])):
            raise ValueError('Executed Session input/outcome differs')
        checked=grade_audit(e/'grade',backend.contract,read(backend.inputs[role]),call['source_sha256'])
        if checked!=g['audit'] or any(g[k]!=original[k] for k in ('reward','category','verification_complete','source_sha256')):
            raise ValueError('Adapter changed actual grading outcome')
        check_toolchain(checked['toolchain'],backend.cfg['toolchain'])
        if original['inputs']['environment_entry']!=backend.cfg['environment_entry_sha256']:
            raise ValueError('Executed environment differs')
    # Classification qualification is separate from Session permissions.
    e=grading/'evidence';plan=read(grading/'plan.json');summary=read(e/'summary.json')
    if sha(grading/'plan.json')!=summary['plan_sha256'] or plan!=read(e/'plan.json') or not summary['all_expected']:
        raise ValueError('No frozen completed grading qualification')
    expected=[('reference_direct','public',1,'pass'),('reference_registered','public',1,'pass'),
        ('reference_direct','terminal',1,'pass'),('reference_direct','heldout',1,'pass'),
        ('address_identity','public',0,'transaction_functional_error'),
        ('address_instead_of_response','public',0,'protocol_timing_error'),
        ('early_complete','public',0,'protocol_timing_error'),
        ('reissue_committed_on_reset','public',0,'protocol_timing_error'),
        ('syntax_error','public',0,'compile_error'),('empty','public',None,'invalid_submission'),
        ('reference_direct','public',None,'infrastructure_error')]
    if [(x['source'],x['role'],x['reward'],x['category']) for x in plan['rows']]!=expected or len(summary['rows'])!=len(expected):
        raise ValueError('Incomplete classification controls')
    for item,record in zip(plan['rows'],summary['rows']):
        d=e/'grades'/item['label'];g=read(d/'result.json')
        if record['label']!=item['label'] or record['result_sha256']!=sha(d/'result.json') or (g['reward'],g['category'])!=(item['reward'],item['category']):
            raise ValueError('Classification evidence changed')
        if item['missing_environment']:
            if g.get('exception_type')!='FileNotFoundError' or 'compile' in g or g['runs'] or (d/'build').exists():
                raise ValueError('Environment fault was not independently classified')
        else:
            checked=grade_audit(d,backend.contract,read(e/'inputs'/(item['role']+'.json')),record['source_sha256'])
            if checked.get('toolchain'):check_toolchain(checked['toolchain'],backend.cfg['toolchain'])
        if item['source'] not in ('syntax_error','empty') and sha(d/'candidate.sv')!=sha(package/'controls'/(item['source']+'.sv')):
            raise ValueError('Control source differs from generated object')
    files={str(p):sha(p) for tree in (native,standalone,grading) for p in sorted(tree.rglob('*'))
           if p.is_file() and '__pycache__' not in p.parts and 'build' not in p.parts}
    receipt=dict(schema='ahb-runtime-qualification-v1',qualified=True,admitted=False,family=backend.task['family'],
        config_sha256=sha(config),toolchain=backend.cfg['toolchain'],environment_entry_sha256=backend.cfg['environment_entry_sha256'],
        sources={n:sha(ROOT/n) for n in RECEIPT_SOURCES},evidence_files=files,
        limits=dict(max_actions=20,max_tests=2,max_requests=20),
        scope='Byte-identical native mechanism; actual AHB adapter/session and independent grading qualification. Each concrete contract needs current grading-obligation controls.',
        limitations=['Trusted locally produced materials only.','Ephemeral work/tmp; shared fixed UID and network namespace. No complete adversarial OS-isolation claim.'])
    write_new(out,receipt);return receipt


def runtime_check(path,config):
    r=read(path)
    if r.get('schema')!='ahb-runtime-qualification-v1' or r.get('qualified') is not True:raise ValueError('No AHB runtime qualification')
    source_match(r['sources'],RECEIPT_SOURCES)
    if r['config_sha256']!=sha(config) or not r['evidence_files'] or any(not Path(p).is_file() or sha(p)!=h for p,h in r['evidence_files'].items()):
        raise ValueError('Runtime or actual evidence changed')
    return r


def admit(package,evidence,runtime,config,out):
    package,evidence,runtime=map(lambda p:Path(p).resolve(),(package,evidence,runtime))
    r=runtime_check(runtime,config);report=controls_audit(package,evidence);cfg=read(config)
    if (read(evidence/'config.json')!={k:cfg[k] for k in ('eda_env_script','ahb','apb')}
            or read(evidence/'freeze.json')['environment_entry_sha256']!=r['environment_entry_sha256']):
        raise ValueError('Instance and runtime environment differ')
    check_toolchain(report['observed_toolchain'],r['toolchain'])
    record=dict(schema='ahb-layered-admission-v1',admitted=True,task_id=report['task_id'],family=r['family'],
        package=str(package),package_manifest_sha256=sha(package/'manifest.json'),control_evidence=str(evidence),control_audit=report,
        runtime_qualification=str(runtime),runtime_qualification_sha256=sha(runtime),config_sha256=sha(config),
        admission_implementation_sha256=sha(__file__),scope='Concrete generated contract and current independent-grading obligations; each future submission receives a fresh independent grade.')
    write_new(out,record);return record


def validate(path,config):
    a=read(path)
    if a.get('schema')!='ahb-layered-admission-v1' or a.get('admitted') is not True:raise ValueError('No AHB task admission')
    if a['admission_implementation_sha256']!=sha(__file__) or a['config_sha256']!=sha(config) or sha(a['runtime_qualification'])!=a['runtime_qualification_sha256']:
        raise ValueError('Admission source or configuration changed')
    r=runtime_check(a['runtime_qualification'],config)
    if a['family']!=r['family'] or sha(Path(a['package'])/'manifest.json')!=a['package_manifest_sha256'] or controls_audit(a['package'],a['control_evidence'])!=a['control_audit']:
        raise ValueError('Concrete task evidence changed')
    if a['task_id']!=a['control_audit']['task_id']:raise ValueError('Task identity differs')
    return a


if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='command',required=True)
    q=s.add_parser('qualify')
    for name in ('native','standalone','grading','package','config','out'):q.add_argument(name)
    a=s.add_parser('admit')
    for name in ('package','evidence','runtime','config','out'):a.add_argument(name)
    v=s.add_parser('verify');v.add_argument('record');v.add_argument('config')
    args=vars(p.parse_args());command=args.pop('command')
    result=validate(args['record'],args['config']) if command=='verify' else globals()[command](**args)
    print({k:result.get(k) for k in ('admitted','qualified','task_id')})
