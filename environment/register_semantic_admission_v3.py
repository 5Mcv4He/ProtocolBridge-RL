"""Layered source-gate readmission, without changing historical functional evidence.

Only the unchanged v2 functional layer may be reused, after its original full
validator succeeds. New source acceptance and Session evidence are mandatory;
the native consumer is qualified separately before any task is pool-runnable.
"""
import argparse
import json
from pathlib import Path
from environment.register_backend_v3 import ROOT, ADAPTER_FILES, sha, read
from environment.register_acceptance_v3 import SOURCES as SESSION_SOURCES
from environment.register_source_acceptance_v3 import audit, audit_session
from environment.register_banked_admission_v1 import GATE_SOURCES as BANK_SOURCES, validate as validate_bank
from environment.register_admission_v2 import validate as validate_fresh
from verification_components.register_source_v3.policy import source_policy

GATE_SOURCES=sorted(set(ADAPTER_FILES+SESSION_SOURCES+BANK_SOURCES+[
    'environment/register_semantic_admission_v3.py','environment/register_source_acceptance_v3.py']))
LANGUAGE=('Submission source uses one unparameterized ANSI module bridge with the supplied port names, order, '
          'directions, unsigned types and literal packed ranges. wire/reg/logic qualifiers may be omitted or repeated '
          'with the direction; equivalent comma grouping is accepted. No parameterized or non-ANSI port declarations, '
          'typedef ports, additional packed dimensions, external references, hierarchy, system tasks or simulation-only '
          'constructs. This is a bounded RTL submission language, not all SystemVerilog. The original source is compiled unchanged.')


def write_new(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x') as f:json.dump(value,f,indent=2);f.write('\n')


def qualification_record(source_run,session_run,package,config):
    source_run,session_run,package=[Path(p).resolve() for p in (source_run,session_run,package)]
    source=audit(package,config,source_run);session=audit_session(package,config,session_run)
    cfg=read(config)
    return dict(schema='register-semantic-runtime-v3',qualified=True,
        source_run=str(source_run),session_run=str(session_run),package=str(package),config_sha256=sha(config),
        environment_entry_sha256=cfg['environment_entry_sha256'],toolchain=cfg['toolchain'],
        source_acceptance=source,session_acceptance=session,
        sources={n:sha(ROOT/n) for n in GATE_SOURCES},language=LANGUAGE,
        scope='Actual semantic gate and deterministic Session. Native SDK qualification remains separate.')


def qualify(source_run,session_run,package,config,out):
    r=qualification_record(source_run,session_run,package,config);write_new(out,r);return r


def runtime_check(path,config):
    r=read(path)
    if r.get('schema')!='register-semantic-runtime-v3' or r.get('qualified') is not True:
        raise ValueError('New source-gate qualification required')
    if r!=qualification_record(r['source_run'],r['session_run'],r['package'],config):
        raise ValueError('Source-gate runtime evidence changed')
    return r


def functional_basis(path,config):
    schema=read(path).get('schema')
    if schema=='register-banked-admission-v1':return validate_bank(path,config)
    if schema=='register-layered-admission-v2':return validate_fresh(path,config)
    raise ValueError('Only independently validated v2 functional controls may be reused')


def instance_record(previous,runtime,config):
    previous,runtime=[Path(p).resolve() for p in (previous,runtime)]
    old=functional_basis(previous,config);q=runtime_check(runtime,config)
    package=Path(old['package']);meta=read(package/'task.json')
    if meta.get('verifier_version')!='apb-register-verifier-v2':raise ValueError('Functional layer changed')
    names=meta['references']+meta['negative_controls']
    if not names or any(source_policy((package/n).read_text()) is not None for n in names):
        raise ValueError('An actual instance control is outside the new source domain')
    # Original receipts are not renewed. Their complete, byte-matched control
    # evidence remains the functional basis of a new source/consumer profile.
    return dict(schema='register-semantic-admission-v3',admitted=True,consumer_qualified=False,
        domain='apb_register_v3',task_id=old['task_id'],package=str(package),
        package_manifest_sha256=old['package_manifest_sha256'],config_sha256=sha(config),
        functional_basis=str(previous),functional_basis_sha256=sha(previous),
        runtime=str(runtime),runtime_sha256=sha(runtime),sources={n:sha(ROOT/n) for n in GATE_SOURCES},
        control_sources={n:sha(package/n) for n in names},language=q['language'],
        reuse_rule='Unchanged v2 contract, stimulus, oracle, classification and complete actual per-instance controls; original validators replayed. New gate/Session separately qualified.',
        scope='New source profile only. Requires new native consumer qualification; old quality hold remains.')


def admit(previous,runtime,config,out):
    r=instance_record(previous,runtime,config);write_new(out,r);return r


def validate(path,config):
    r=read(path)
    if r.get('schema')!='register-semantic-admission-v3' or r.get('admitted') is not True:
        raise ValueError('Semantic source readmission required')
    if r!=instance_record(r['functional_basis'],r['runtime'],config):raise ValueError('Readmission dependencies changed')
    return r


if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='command',required=True)
    for command,names in [('qualify',['source_run','session_run','package','config','out']),
                          ('admit',['previous','runtime','config','out']),('validate',['path','config'])]:
        sub=s.add_parser(command)
        for n in names:sub.add_argument(n)
    a=vars(p.parse_args());command=a.pop('command');r=globals()[command](**a)
    print(json.dumps({k:r[k] for k in ('schema','qualified','admitted','consumer_qualified','task_id') if k in r}))
