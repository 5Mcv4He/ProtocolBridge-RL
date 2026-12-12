"""Source-matched instance admission using complete shared-build control banks.

This is a new admission profile, not an upgrade of historical receipts. Bank
qualification compares a real execution with independently compiled controls;
every new instance still executes all its own controls. Candidate grading and
the previously qualified runtime remain unchanged. Consumer qualification is
deliberately separate: this receipt alone does not make a task pool-runnable.
"""
import argparse
import hashlib
import json
import os
import tarfile
from pathlib import Path
from environment.register_admission_v2 import runtime_check, write_new, RECEIPT_SOURCES
from task_families.apb_register_v2.generate import ROOT, inputs
from task_families.router_v3.toolchain import check as check_toolchain
from verification_components.register_build_v2.bank import SOURCES, audit, packages, sha, read
from verification_components.register_build_v2.study import compare, SOURCES as COMPARISON_SOURCES

GATE_SOURCES=sorted(set(SOURCES+RECEIPT_SOURCES+[
    'environment/register_banked_admission_v1.py','environment/frozen_eda_job_v1.py',
    'environment/durable_job.py']))


def archive_check(directory):
    """Compare every archived regular file with its extracted evidence bytes."""
    d=Path(directory);seen=set()
    with tarfile.open(d/'evidence.tgz','r:gz') as tar:
        for entry in tar:
            p=Path(entry.name)
            if p.is_absolute() or '..' in p.parts or not (entry.isfile() or entry.isdir()):
                raise ValueError('Invalid evidence member')
            if not entry.isfile():continue
            if entry.name in seen:raise ValueError('Duplicate evidence member')
            seen.add(entry.name)
            h=hashlib.sha256(tar.extractfile(entry).read()).hexdigest()
            if sha(d/'evidence'/p)!=h:raise ValueError('Extracted evidence differs from archive')
    return seen


def execution(directory,config):
    d=Path(directory).resolve();e=d/'evidence';archived=archive_check(d)
    p=read(e/'plan.json');cfg=read(config);deployed=read(d/'deployment.json')
    request=read(e/'request.json');job=read(d/'job.json')
    if (deployed['config_sha256']!=sha(config) or request!=deployed['request']
            or job.get('status')!='finished' or job.get('exit_code')!=0
            or request.get('module')!='verification_components.register_build_v2.bank'
            or request.get('args')!=['run','plan.json','config.json','study']
            or request.get('identity',{}).get('plan_sha256')!=sha(e/'plan.json')
            or request['identity'].get('model_calls')!=0
            or read(e/'config.json')!={k:cfg[k] for k in ('eda_env_script','apb_vip_root')}):
        raise ValueError('Execution provenance differs')
    expected={n:sha(ROOT/n) for n in SOURCES+['environment/durable_job.py']}
    expected.update({n:sha(e/n) for n in ('plan.json','config.json')})
    for row,package in zip(p['packages'],packages(e/'plan.json',p)):
        relative=Path(row['path'])
        if relative.is_absolute() or '..' in relative.parts or package.parent!=e:
            raise ValueError('Unexpected deployed package location')
        inputs(package)
        expected.update({str(relative/f.relative_to(package)):sha(f)
                         for f in package.rglob('*') if f.is_file()})
    if request.get('files')!=expected:raise ValueError('Deployed dependency closure changed')
    report=audit(e/'plan.json',e/'config.json',e/'study')
    required={'request.json','plan.json','config.json','study/result.json','study/freeze.json',
              'study/bank/backend.json','study/bank/manifest.json','study/bank/compile.log'}
    required.update('study/bank/'+n for n in read(e/'study/bank/manifest.json')['files'])
    required.update('study/bank/simulation-%d.log'%x['index'] for x in report['rows'])
    required.update('study/bank/selection-'+n+'.log' for n in p['invalid_selection_checks'])
    required.update(n for n in expected if n not in SOURCES+['environment/durable_job.py'])
    if not required<=archived:raise ValueError('Evidence archive missing required records')
    if report['environment_entry_sha256']!=cfg['environment_entry_sha256']:
        raise ValueError('Environment differs from runtime configuration')
    check_toolchain(report['toolchain'],cfg['toolchain'])
    return report


def qualification_report(bank,matched,config):
    bank=Path(bank).resolve();matched=Path(matched).resolve();new=execution(bank,config)
    archived=archive_check(matched);e=matched/'evidence';p=read(e/'plan.json')
    deployment=read(matched/'deployment.json');request=read(e/'request.json')
    if (read(matched/'job.json').get('exit_code')!=0 or deployment['config_sha256']!=sha(config)
            or deployment['request']!=request or request.get('module')!='verification_components.register_build_v2.study'
            or request.get('args')!=['run','plan.json','config.json','study']
            or request.get('identity',{}).get('plan_sha256')!=sha(e/'plan.json')
            or request['identity'].get('model_calls')!=0):
        raise ValueError('Incomplete or different fresh comparison execution')
    expected={n:sha(ROOT/n) for n in COMPARISON_SOURCES+['environment/durable_job.py']}
    expected.update({n:sha(e/n) for n in ('plan.json','config.json')})
    for row in p['packages']:
        relative=Path(row['path']);package=(e/relative).resolve()
        if relative.is_absolute() or '..' in relative.parts or package.parent!=e:
            raise ValueError('Unexpected comparison material location')
        inputs(package)
        expected.update({str(relative/f.relative_to(package)):sha(f) for f in package.rglob('*') if f.is_file()})
    if request.get('files')!=expected:raise ValueError('Fresh comparison dependency closure differs')
    required={'request.json','plan.json','config.json','study/result.json','study/freeze.json'}
    required.update(str(f.relative_to(e)) for f in (e/'study').rglob('*')
                    if f.is_file() and 'build' not in f.relative_to(e).parts and '__pycache__' not in f.parts)
    if not required<=archived:raise ValueError('Incomplete archived fresh comparison')
    # Historical comparison has relative material paths. Do not modify its
    # frozen plan or implementation merely to replay it from another location.
    previous=Path.cwd()
    try:
        os.chdir(matched/'evidence');old=compare('plan.json','config.json','study')
    finally:os.chdir(previous)
    if (old['rows']!=new['rows'] or old['toolchain']!=new['toolchain']
            or sha(matched/'evidence/config.json')!=sha(bank/'evidence/config.json')
            or read(matched/'evidence/study/freeze.json')['environment_entry_sha256']!=new['environment_entry_sha256']):
        raise ValueError('New bank does not reproduce independently compiled controls')
    if len({x['task_id'] for x in new['rows']})<2 or sum(x['positive'] for x in new['rows'])<6:
        raise ValueError('Qualification requires multiple contracts and legal structures')
    return dict(schema='register-bank-method-qualification-v1',qualified=True,admitted=False,
        bank=str(bank),matched=str(matched),config_sha256=sha(config),
        sources={n:sha(ROOT/n) for n in GATE_SOURCES},
        archives={str(d/'evidence.tgz'):sha(d/'evidence.tgz') for d in (bank,matched)},
        matched_controls=new['controls'],actual_bank_audit=new,
        scope='Canonical register v2 controls only; representative method comparison plus mandatory complete per-instance controls.',
        limitations=['Trusted local evidence, not a signed attestation.',
                    'Finite comparison is not a proof of every parameter combination.',
                    'No arbitrary submitted-source cache and no scoring-result reuse.'])


def qualify(bank,matched,config,out):
    r=qualification_report(bank,matched,config);write_new(out,r);return r


def method_check(path,config):
    q=read(path)
    if q!=qualification_report(q['bank'],q['matched'],config):
        raise ValueError('Bank method qualification changed')
    return q


def instance_record(package,bank,method,runtime,config):
    package,bank,method,runtime=[Path(x).resolve() for x in (package,bank,method,runtime)]
    q=method_check(method,config);r=runtime_check(runtime,config)
    c,meta=inputs(package);report=execution(bank,config)
    if meta['family']!=r['family'] or meta.get('verifier_version')!='apb-register-verifier-v2':
        raise ValueError('Outside qualified register domain')
    manifest=read(bank/'evidence/study/bank/manifest.json')
    selected=[x for x in manifest['rows'] if x['task_id']==c['task_id']]
    names=meta['references']+meta['negative_controls']
    if ([x['source'] for x in selected]!=names
            or any(x['package_manifest_sha256']!=sha(package/'manifest.json')
                   or x['contract']!=c or x['source_sha256']!=sha(package/x['source']) for x in selected)):
        raise ValueError('Missing or different concrete instance controls')
    rows=[x for x in report['rows'] if x['task_id']==c['task_id']]
    if (report['toolchain']!=q['actual_bank_audit']['toolchain']
            or report['environment_entry_sha256']!=r['environment_entry_sha256']):
        raise ValueError('Method, instance and runtime environments differ')
    return dict(schema='register-banked-admission-v1',admitted=True,consumer_qualified=False,
        domain='apb_register_v2',task_id=c['task_id'],package=str(package),
        package_manifest_sha256=sha(package/'manifest.json'),bank=str(bank),
        bank_archive_sha256=sha(bank/'evidence.tgz'),method=str(method),method_sha256=sha(method),
        runtime=str(runtime),runtime_sha256=sha(runtime),config_sha256=sha(config),
        sources={n:sha(ROOT/n) for n in GATE_SOURCES},
        controls=rows,positive_controls=len(meta['references']),negative_controls=len(meta['negative_controls']),
        actual_instance_simulations=len(rows),shared_bank_compiles=1,
        scope='Complete actual instance controls plus exact qualified runtime; independent submissions still use the unchanged fresh grader. Consumer qualification required separately.')


def admit(package,bank,method,runtime,config,out):
    r=instance_record(package,bank,method,runtime,config);write_new(out,r);return r


def validate(path,config):
    a=read(path)
    if a.get('schema')!='register-banked-admission-v1' or a.get('admitted') is not True:
        raise ValueError('No banked admission')
    if a!=instance_record(a['package'],a['bank'],a['method'],a['runtime'],config):
        raise ValueError('Banked admission changed')
    return a


if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='command',required=True)
    for command,names in [('qualify',['bank','matched','config','out']),
                          ('admit',['package','bank','method','runtime','config','out']),
                          ('validate',['path','config'])]:
        sub=s.add_parser(command)
        for name in names:sub.add_argument(name)
    a=vars(p.parse_args());command=a.pop('command');r=globals()[command](**a)
    print(json.dumps({k:r[k] for k in ('schema','qualified','admitted','consumer_qualified','task_id') if k in r}))
