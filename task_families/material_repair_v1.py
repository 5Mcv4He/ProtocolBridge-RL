"""Produce bounded repair starters from source-matched functional controls.

A starter is a new delivery condition of an existing engineering contract,
not a new functional contract or inherited runtime admission. Its defective
source must have an actual functional/timing rejection under the current base
admission. No private vectors or verifier source enter the solver materials.
"""
import argparse,hashlib,json,re,tempfile
from pathlib import Path
from environment.material_admission_batch_v1 import ADAPTERS,SOURCES as ADMISSION_SOURCES
from environment.frozen_eda_job_v1 import sha
ROOT=Path(__file__).resolve().parents[1]
SOURCES=sorted(set(ADMISSION_SOURCES+['task_families/material_repair_v1.py']))


def read(p):return json.loads(Path(p).read_text())
def write(p,v):Path(p).write_text(json.dumps(v,indent=2)+'\n')


def control(domain,admission,config,name):
    if domain not in ADAPTERS:raise ValueError('Unsupported engineering domain')
    if not isinstance(name,str) or not re.fullmatch('[a-z][a-z0-9_]*',name):raise ValueError('Exact bounded control name required')
    a=ADAPTERS[domain].validate(admission,config);p=Path(a['package']);e=Path(a['control_evidence'])
    categories={'transaction_functional_error','protocol_timing_error'}
    if domain=='apb_register_v2':
        relative='fixtures/'+name+'.sv';meta=read(p/'task.json')
        if relative not in meta['negative_controls'] or name=='initial_template':raise ValueError('Applicable functional defect required')
        r=read(e/'controls/result.json');rows=[x for x in r['rows'] if x['source']==relative]
        if len(rows)!=1:raise ValueError('Unique actual defect run required')
        x=rows[0];g=e/'controls'/x['label'];actual=read(g/'result.json')
        if x['positive'] or not x['accepted'] or actual['compile_exit']!=0 or actual['reward']!=0 or actual['category'] not in categories:
            raise ValueError('Compile/timeout/environment failure is not a functional defect witness')
        witnesses=[dict(category=actual['category'],source_sha256=actual['source_sha256'],result_sha256=sha(g/'result.json'),log_sha256=sha(g/'simulation.log'))]
    else:
        meta=read(p/'manifest.json');controls=[x for x in meta['controls'] if x['name']==name]
        if len(controls)!=1 or controls[0]['positive'] or controls[0]['fault']==9:raise ValueError('Non-template functional defect required')
        relative=controls[0]['path'];rows=[x for x in a['control_audit']['rows'] if x['name']==name]
        if not rows or any(x['verdict']['reward']!=0 or x['verdict']['category'] not in categories for x in rows):
            raise ValueError('Current actual functional defect witness required')
        witnesses=[dict(category=x['verdict']['category'],source_sha256=x['source_sha256'],log_sha256=x['log_sha256'],reset_phase=x['reset_phase'],pipeline=x['pipeline']) for x in rows]
    source=p/relative
    if any(x['source_sha256']!=sha(source) for x in witnesses):raise ValueError('Witness does not describe starter source')
    return a,source,witnesses


def generate(domain,admission,config,name,repair_id,out):
    if not isinstance(repair_id,str) or not re.fullmatch('repair_[a-z][a-z0-9_]{0,60}_v1',repair_id):raise ValueError('Bounded repair identity required')
    a,source,witnesses=control(domain,admission,config,name);p=Path(a['package']);out=Path(out);out.mkdir(parents=True,exist_ok=False);(out/'workspace').mkdir()
    raw=source.read_bytes();(out/'workspace/bridge.sv').write_bytes(raw)
    prefix='# Repair the provided implementation\n\nBring the provided RTL into compliance with the complete contract below. Only bridge.sv may be modified. Public tools and final verification remain independently controlled.\n\n'
    (out/'spec.md').write_text(prefix+(p/'spec.md').read_text())
    contract=read(p/'contract.json');write(out/'contract.json',contract)
    meta=dict(schema='qualified-control-repair-starter-v1',repair_id=repair_id,domain=domain,task_form='rtl_repair',base_task_id=a['task_id'],
        new_functional_contract=False,base_admission_sha256=sha(admission),base_manifest_sha256=a['package_manifest_sha256'],
        config_sha256=sha(config),producer_sha256=sha(__file__),source_dependencies={n:sha(ROOT/n) for n in SOURCES},control_name=name,origin='controlled_functional_mutation',
        initial_sha256=sha(out/'workspace/bridge.sv'),witnesses=witnesses,
        base_runtime_qualification_sha256=a['runtime_qualification_sha256'],
        solver_visible=['spec.md','workspace/bridge.sv'],writable=['workspace/bridge.sv'],
        runtime_admitted=False,model_trials=0,scope='Current-source defect witness and canonical starter materials; a repair-view consumer still requires independent qualification.')
    write(out/'starter.json',meta)
    manifest=dict(schema='repair-starter-materials-v1',repair_id=repair_id,files={str(f.relative_to(out)):sha(f) for f in out.rglob('*') if f.is_file()},runtime_admitted=False)
    write(out/'manifest.json',manifest);return meta


def validate(package,admission,config):
    p=Path(package);m=read(p/'starter.json')
    if any(f.is_symlink() for f in p.rglob('*')):raise ValueError('Symlinked starter forbidden')
    with tempfile.TemporaryDirectory() as temp:
        expected=Path(temp)/'starter';generate(m['domain'],admission,config,m['control_name'],m['repair_id'],expected)
        expected_files={str(f.relative_to(expected)):sha(f) for f in expected.rglob('*') if f.is_file()}
    actual={str(f.relative_to(p)):sha(f) for f in p.rglob('*') if f.is_file()}
    if actual!=expected_files:raise ValueError('Complete canonical starter differs')
    return m


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('domain',choices=sorted(ADAPTERS));p.add_argument('admission');p.add_argument('config');p.add_argument('control');p.add_argument('repair_id');p.add_argument('out');a=p.parse_args()
    print(json.dumps(generate(a.domain,a.admission,a.config,a.control,a.repair_id,a.out),indent=2))
