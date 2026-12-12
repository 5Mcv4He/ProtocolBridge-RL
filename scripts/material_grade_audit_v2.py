"""Offline corrected-register grade audit; no EDA, model calls or candidate selection."""
from pathlib import Path
from environment.register_backend_v2 import Backend,read,sha
from environment.register_admission_v2 import verify_execution
from task_families.apb_register_v2.campaign import source_policy
from scripts.register_grade_audit import grade_cost as measured_cost


def audit_grade(directory,package,trial,role,domain,config):
    if domain!='apb_register_v2':raise ValueError('Unsupported corrected domain')
    d,p=Path(directory),Path(package);r=read(d/'result.json');h=sha(d/'candidate.sv')
    if r['evaluation_role']!=role or r['source_sha256']!=h:raise ValueError('Role or candidate differs')
    if r['category']=='invalid_submission':
        try:reason=source_policy((d/'candidate.sv').read_text())
        except UnicodeDecodeError:reason='invalid_encoding'
        if not reason or r.get('reason')!=reason or r['reward'] is not None or (d/'deployment.json').exists():
            raise ValueError('Unjustified pre-execution rejection')
        return True
    b=Backend(p,sha(p/'manifest.json'),config,trial['inputs'],trial['seeds'])
    if b.input_sha256!=trial['input_sha256'] or r['frozen_input_sha256']!=trial['input_sha256'][role]:raise ValueError('Frozen role inputs differ')
    verify_execution(b,d,role)
    return True


def grade_cost(path,domain):
    if domain!='apb_register_v2':raise ValueError('Unsupported corrected domain')
    return measured_cost(path)
