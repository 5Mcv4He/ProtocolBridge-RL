"""Canonical repair starters from independently audited public model failures.

The public, actually tested candidate is preserved byte-for-byte. Heldout and
terminal outcomes are not used to select it. Full episode replay checks archival
consistency; only the selected public grade supplies the defect witness.
No EDA or model inference is performed here, and no runtime admission is granted.
"""
import argparse
import json
import re
import tempfile
from pathlib import Path
from environment.ahb_backend_v1 import ROOT, read, sha
from environment.material_domains_v1 import load
from environment.native_tools.run_material_v1 import required_sources
from scripts.check_material_replay import check as replay
from scripts.material_grade_audit import audit_grade

DOMAIN='ahb_to_apb_v1'
SOURCES=sorted(required_sources(DOMAIN)|{
    'task_families/historical_repair_v1.py','scripts/check_material_replay.py',
    'scripts/material_grade_audit.py','scripts/register_grade_audit.py',
    'environment/material_domains_v1.py','environment/package_session.py'})
PREFIX=('# Repair the provided implementation\n\n'
        'Bring the provided RTL into compliance with the complete contract below. '
        'Only bridge.sv may be modified. Public tools and final verification remain independently controlled.\n\n')
CATEGORIES={'transaction_functional_error','protocol_timing_error'}


def witness(episode,public_run,admission,config):
    episode=Path(episode).resolve()
    if not isinstance(public_run,str) or not re.fullmatch(r'public-[0-9]{2}',public_run):
        raise ValueError('Only an explicit actually executed public test may supply a witness')
    plan=read(episode/'freeze.json')
    if plan.get('domain')!=DOMAIN or plan.get('schema')!='native-engineering-material-study-v1' or plan.get('mode')!='model':
        raise ValueError('Only the qualified AHB real-model profile is supported')
    if len(plan['trials'])!=1:raise ValueError('One sealed model episode required')
    row=plan['trials'][0]
    if sha(admission)!=row['admission_sha256'] or sha(config)!=plan['config_sha256']:
        raise ValueError('Base admission or tool configuration differs')
    a=load(DOMAIN).validate(admission,config)
    if a['task_id']!=row['task_id']:raise ValueError('Base task identity differs')
    audit=replay(episode)
    if not audit['accepted'] or audit['scope']!='completed_runtime':raise ValueError('Complete audited model episode required')
    d=episode/'session'/public_run;r=read(d/'result.json')
    audit_grade(d,a['package'],row,'public',DOMAIN,config)
    source=d/'candidate.sv';h=sha(source)
    if r.get('reward')!=0 or r.get('category') not in CATEGORIES or r.get('evaluation_role')!='public' or r.get('source_sha256')!=h:
        raise ValueError('Confirmed public functional/timing failure required; not compile, timeout, invalid or environment failure')
    if r.get('compile',{}).get('exit_code')!=0:
        raise ValueError('Actual successful compilation required for a defect witness')
    # A real model edit and a delivered public test must refer to these bytes.
    calls=read(episode/'session/native-calls.json')
    if not any(c['request']['name']=='edit' and c['observation'].get('status')=='EDITED' and c['observation'].get('source_sha256')==h for c in calls):
        raise ValueError('Candidate was not an actual model edit')
    if not any(c['request']['name']=='test' and c['observation'].get('status')=='FAIL' and c['observation'].get('source_sha256')==h and c.get('transport_returned') for c in calls):
        raise ValueError('Public failure was not actually returned through the tool')
    return a,source,dict(category=r['category'],source_sha256=h,result_sha256=sha(d/'result.json'),
        evidence_sha256=sha(d/'evidence.tgz'),public_run=public_run,
        episode_plan_sha256=sha(episode/'freeze.json'),episode_completion_sha256=sha(episode/'completion.json'),
        origin='historical_model_edit',selection_evidence='actual_public_functional_failure',
        heldout_used_for_selection=False,posthoc_grading=False)


def generate(episode,public_run,admission,config,repair_id,out):
    if not isinstance(repair_id,str) or not re.fullmatch(r'repair_[a-z][a-z0-9_]{0,60}_v1',repair_id):
        raise ValueError('Bounded repair identity required')
    a,source,w=witness(episode,public_run,admission,config)
    out=Path(out);out.mkdir(parents=True,exist_ok=False);(out/'workspace').mkdir()
    p=Path(a['package']);(out/'workspace/bridge.sv').write_bytes(source.read_bytes())
    (out/'spec.md').write_text(PREFIX+(p/'spec.md').read_text())
    (out/'contract.json').write_bytes((p/'contract.json').read_bytes())
    meta=dict(schema='historical-model-repair-starter-v1',repair_id=repair_id,domain=DOMAIN,
        base_task_id=a['task_id'],task_form='rtl_repair',new_functional_contract=False,
        episode=str(Path(episode).resolve()),public_run=public_run,origin=w['origin'],
        base_admission_sha256=sha(admission),base_manifest_sha256=a['package_manifest_sha256'],config_sha256=sha(config),
        initial_sha256=sha(out/'workspace/bridge.sv'),witness=w,sources={n:sha(ROOT/n) for n in SOURCES},
        solver_visible=['spec.md','workspace/bridge.sv'],writable=['workspace/bridge.sv'],
        runtime_admitted=False,scope='Canonical unchanged public-failure starter, not inherited reward or new runtime qualification.')
    (out/'starter.json').write_text(json.dumps(meta,indent=2)+'\n')
    manifest=dict(schema='historical-repair-materials-v1',repair_id=repair_id,
        files={str(f.relative_to(out)):sha(f) for f in out.rglob('*') if f.is_file()},runtime_admitted=False)
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');return meta


def validate(package,admission,config):
    p=Path(package);m=read(p/'starter.json')
    if p.is_symlink() or any(f.is_symlink() for f in p.rglob('*')):raise ValueError('Symlinked repair materials forbidden')
    if m.get('schema')!='historical-model-repair-starter-v1':raise ValueError('Wrong starter schema')
    with tempfile.TemporaryDirectory() as tmp:
        expected=Path(tmp)/'starter';generate(m['episode'],m['public_run'],admission,config,m['repair_id'],expected)
        wanted={str(f.relative_to(expected)):sha(f) for f in expected.rglob('*') if f.is_file()}
    actual={str(f.relative_to(p)):sha(f) for f in p.rglob('*') if f.is_file()}
    if actual!=wanted:raise ValueError('Canonical repair starter or source evidence changed')
    return m


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('episode','public_run','admission','config','repair_id','out'):p.add_argument(n)
    r=generate(**vars(p.parse_args()));print(json.dumps({k:r[k] for k in ('repair_id','base_task_id','initial_sha256','runtime_admitted')}))
