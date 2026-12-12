"""AHB instance admission with independently replayed shared-build evidence.

Public mechanism and runtime qualifications are source-matched. Every concrete
instance still needs all its controls and scenarios. No historical verdict is
inherited and this receipt alone does not qualify a new consumer profile.
"""
import argparse
import hashlib
import json
import os
import tarfile
from contextlib import contextmanager
from pathlib import Path
from environment.ahb_admission_v1 import runtime_check, write_new, RECEIPT_SOURCES
from task_families.ahb_to_apb_v1.instance_controls import build, read
from task_families.ahb_to_apb_v1.control_bank import sha
from task_families.router_v3.toolchain import check as check_toolchain
from verification_components.ahb_shared_v1.compare import audit as compare_audit, audit_shared, SOURCES as METHOD_SOURCES
from verification_components.ahb_shared_v1.production import items, SOURCES as PRODUCTION_SOURCES
ROOT=Path(__file__).resolve().parents[1]
GATE_SOURCES=sorted(set(RECEIPT_SOURCES+PRODUCTION_SOURCES+[
    'environment/ahb_banked_admission_v1.py','environment/frozen_eda_job_v1.py','environment/durable_job.py']))


@contextmanager
def working(path):
    old=Path.cwd()
    try:os.chdir(path);yield
    finally:os.chdir(old)


def archive_check(directory):
    d=Path(directory);seen=set()
    with tarfile.open(d/'evidence.tgz','r:gz') as tar:
        for row in tar:
            p=Path(row.name)
            if p.is_absolute() or '..' in p.parts or not(row.isfile() or row.isdir()):raise ValueError('Invalid archive member')
            if not row.isfile():continue
            if row.name in seen:raise ValueError('Duplicate archive member')
            seen.add(row.name)
            if sha(d/'evidence'/p)!=hashlib.sha256(tar.extractfile(row).read()).hexdigest():raise ValueError('Archive and extracted bytes differ')
    return seen


def provenance(directory,config,comparison=False):
    d=Path(directory).resolve();e=d/'evidence';archived=archive_check(d)
    cfg=read(config);p=read(e/'plan.json');r=read(e/'request.json');deploy=read(d/'deployment.json');job=read(d/'job.json')
    module='verification_components.ahb_shared_v1.'+('compare' if comparison else 'production')
    args=['run','plan.json','study','--config','config.json'] if comparison else ['plan.json','config.json','study']
    if (job.get('status')!='finished' or job.get('exit_code')!=0 or deploy['request']!=r or deploy['config_sha256']!=sha(config)
            or r.get('module')!=module or r.get('args')!=args or r['identity'].get('plan_sha256')!=sha(e/'plan.json')
            or r['identity'].get('models')!=0 or read(e/'config.json')!={k:cfg[k] for k in ('eda_env_script','ahb','apb')}):
        raise ValueError('Actual execution provenance differs')
    sources=METHOD_SOURCES if comparison else PRODUCTION_SOURCES
    expected={n:sha(ROOT/n) for n in sources+['environment/durable_job.py']}
    expected.update({n:sha(e/n) for n in ('plan.json','config.json')})
    for row in p['instances']:
        for key in ('package','input'):
            q=Path(row[key])
            if q.is_absolute() or len(q.parts)!=1 or q.name in ('.','..') or str(q)!=row[key]:raise ValueError('Unexpected material path')
        package=e/row['package']
        expected[row['input']]=sha(e/row['input'])
        expected.update({str(Path(row['package'])/f.relative_to(package)):sha(f) for f in package.rglob('*') if f.is_file() and '__pycache__' not in f.parts})
    if r.get('files')!=expected:raise ValueError('Deployed dependency closure differs')
    required={'request.json','plan.json','config.json','study/result.json','study/freeze.json'} if not comparison else {'request.json','plan.json','config.json','study/result.json'}
    required.update(n for n in expected if n not in sources+['environment/durable_job.py'])
    required.update(str(f.relative_to(e)) for f in (e/'study').rglob('*') if f.is_file() and 'build' not in f.parts and '__pycache__' not in f.parts)
    if not required<=archived:raise ValueError('Required evidence not archived')
    return e,p,cfg


def qualification_report(matched,config):
    matched=Path(matched).resolve();e,p,cfg=provenance(matched,config,True)
    with working(e):report=compare_audit('plan.json','study')
    if report!=read(e/'study/result.json') or report['instances']<2 or report['scenario_pairs']<40:raise ValueError('No complete representative comparison')
    if read(e/'study/shared/freeze.json')['environment_entry_sha256']!=cfg['environment_entry_sha256']:raise ValueError('Environment changed')
    check_toolchain(report['shared']['observed_toolchain'],cfg['toolchain'])
    return dict(schema='ahb-shared-method-qualification-v1',qualified=True,admitted=False,matched=str(matched),
        archive_sha256=sha(matched/'evidence.tgz'),config_sha256=sha(config),sources={n:sha(ROOT/n) for n in GATE_SOURCES},
        comparison=report,scope='Canonical finite AHB controls, 2–4-instance assembly; each instance requires complete actual controls. Representative comparison measured two instances.',
        limitations=['Trusted local evidence, not cryptographic execution attestation.','No arbitrary candidate cache or inherited score.'])


def qualify(matched,config,out):
    r=qualification_report(matched,config);write_new(out,r);return r


def method_check(path,config):
    q=read(path)
    if q!=qualification_report(q['matched'],config):raise ValueError('Method qualification changed')
    return q


def execution(directory,config):
    e,p,cfg=provenance(directory,config)
    selected=items(p,e);report=audit_shared(selected,e/'study')
    if (read(e/'study/freeze.json')['environment_entry_sha256']!=cfg['environment_entry_sha256']
            or read(e/'study/production.json')['execution']!=report):raise ValueError('Production summary or environment differs')
    check_toolchain(report['observed_toolchain'],cfg['toolchain'])
    return selected,report


def instance_record(package,bank,method,runtime,config):
    package,bank,method,runtime=[Path(x).resolve() for x in (package,bank,method,runtime)]
    q=method_check(method,config);r=runtime_check(runtime,config);selected,report=execution(bank,config)
    c=read(package/'contract.json');manifest=sha(package/'manifest.json')
    matches=[i for i,x in enumerate(selected) if read(x['package']/'contract.json')['task_id']==c['task_id']]
    if len(matches)!=1:raise ValueError('One exact instance required')
    i=matches[0];deployed=selected[i]['package']
    if sha(deployed/'manifest.json')!=manifest or read(deployed/'contract.json')!=c:raise ValueError('Selected contract differs')
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:canonical=build(package,selected[i]['input'],Path(tmp)/'bank')
    actual=read(bank/'evidence/study/bank/manifest.json')['instances'][i]
    if actual['bank']!=canonical or actual['package_manifest_sha256']!=manifest:raise ValueError('Concrete canonical controls differ')
    if (report['observed_toolchain']!=q['comparison']['shared']['observed_toolchain']
            or r['environment_entry_sha256']!=read(bank/'evidence/study/freeze.json')['environment_entry_sha256']):raise ValueError('Qualified environment differs')
    rows=[x for x in report['rows'] if x['instance']==i]
    return dict(schema='ahb-banked-admission-v1',admitted=True,consumer_qualified=False,domain='ahb_to_apb_banked_v1',
        family=r['family'],task_id=c['task_id'],package=str(package),package_manifest_sha256=manifest,
        bank=str(bank),bank_archive_sha256=sha(bank/'evidence.tgz'),method=str(method),method_sha256=sha(method),
        runtime=str(runtime),runtime_sha256=sha(runtime),config_sha256=sha(config),sources={n:sha(ROOT/n) for n in GATE_SOURCES},
        instance_index=i,controls=rows,positive_controls=sum(x['positive'] for x in canonical['rows']),
        negative_controls=sum(not x['positive'] for x in canonical['rows']),actual_instance_simulations=len(rows),shared_bank_compiles=1,
        scope='Actual complete instance control bank plus source-matched runtime. New consumer profile needs separate qualification. Every future submission receives an independent fresh grade.')


def admit(package,bank,method,runtime,config,out):
    r=instance_record(package,bank,method,runtime,config);write_new(out,r);return r


def validate(path,config):
    a=read(path)
    if a.get('schema')!='ahb-banked-admission-v1' or a.get('admitted') is not True:raise ValueError('No shared AHB instance admission')
    if a!=instance_record(a['package'],a['bank'],a['method'],a['runtime'],config):raise ValueError('Admission changed')
    return a


if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    for name,fields in [('qualify',['matched','config','out']),('admit',['package','bank','method','runtime','config','out']),('validate',['path','config'])]:
        s=sub.add_parser(name)
        for f in fields:s.add_argument(f)
    a=vars(p.parse_args());r=globals()[a.pop('command')](**a)
    print(json.dumps({k:r[k] for k in ('schema','qualified','admitted','task_id','consumer_qualified') if k in r}))
