"""Offline domain dispatch: recheck actual evidence, never run EDA or choose RTL."""
from pathlib import Path
from environment.ahb_backend_v1 import read,sha
from environment.material_domains_v1 import load


def audit_grade(directory, package, trial, role, domain, config):
    if domain=='apb_register_v1':
        from scripts.register_grade_audit import audit_grade as check
        return check(directory,package,trial,role)
    if domain!='ahb_to_apb_v1':raise ValueError('Unsupported qualified domain')
    from task_families.ahb_to_apb_v1.grade import source_policy
    from task_families.ahb_to_apb_v1.grade_audit import audit
    from task_families.router_v3.toolchain import check as check_toolchain
    d,p=Path(directory),Path(package);r=read(d/'result.json');source=sha(d/'candidate.sv')
    if r['evaluation_role']!=role or r['source_sha256']!=source:raise ValueError('Role or candidate changed')
    if r['category']=='invalid_submission':
        try:reason=source_policy((d/'candidate.sv').read_text())
        except UnicodeDecodeError:reason='invalid_encoding'
        if not reason or r.get('reason')!=reason or r['reward'] is not None or (d/'deployment.json').exists():raise ValueError('Unjustified pre-execution rejection')
        return True
    b=load(domain).Backend(p,sha(p/'manifest.json'),config,trial['inputs'],trial['seeds'])
    dep=read(d/'deployment.json');identity=b.identity(role,source);e=d/'evidence';g=e/'grade'
    if (dep['request']['identity']!=identity or read(e/'request.json')!=dep['request']
        or sha(d/'evidence.tgz')!=r['evidence_sha256']):raise ValueError('Execution request differs')
    for name in ('candidate.sv','contract.json','input.json','config.json'):
        if sha(e/name)!=dep['request']['files'][name]:raise ValueError('Executed file differs')
    original=read(g/'result.json');checked=audit(g,b.contract,read(trial['inputs'][role]),source)
    expected=dict(original,package_manifest_sha256=b.manifest_sha256,input_sha256=b.input_sha256[role],evidence_sha256=sha(d/'evidence.tgz'),audit=checked)
    if expected!=r:raise ValueError('Adapter result differs from actual grade')
    expected_exit=0 if r['category'] in ('pass','compile_error','transaction_functional_error','protocol_timing_error','invalid_submission') else 2
    if read(d/'job.json').get('exit_code')!=expected_exit:raise ValueError('Process outcome differs')
    if original['inputs']['environment_entry']!=b.cfg['environment_entry_sha256']:raise ValueError('Tool entry differs')
    if checked.get('toolchain'):check_toolchain(checked['toolchain'],b.cfg['toolchain'])
    return True


def grade_cost(path,domain):
    if domain=='apb_register_v1':
        from scripts.register_grade_audit import grade_cost as get
        return get(path)
    if domain!='ahb_to_apb_v1':raise ValueError('Unsupported domain')
    r=read(Path(path)/'result.json');runs=r.get('runs',[])
    return dict(compile_attempts=int('compile' in r),simulation_attempts=len(runs),
        compile_wall_seconds=r.get('compile',{}).get('wall_seconds'),
        simulation_wall_seconds=sum(x['execution']['wall_seconds'] for x in runs) if runs else None,
        grade_wall_seconds=r.get('wall_seconds'),scope='Measured subprocess wall time; transport excluded.')
