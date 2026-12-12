"""Two-file historical repair view over an unchanged admitted AHB contract."""
from pathlib import Path
from task_families import historical_repair_v1 as materials
from environment.frozen_eda_job_v1 import sha

ROOT=Path(__file__).resolve().parents[1]
SOURCES=sorted(set(materials.SOURCES+['environment/history_repair_view_v1.py']))
FIELDS={'starter','manifest_sha256','repair_id','initial_sha256'}


def resolve(binding,domain,admission,config,base_task_id):
    if domain!=materials.DOMAIN:raise ValueError('Only witnessed AHB model-repair views supported')
    if not isinstance(binding,dict) or set(binding)!=FIELDS:raise ValueError('Exact repair binding required')
    p=Path(binding['starter'])
    if sha(p/'manifest.json')!=binding['manifest_sha256']:raise ValueError('Repair manifest changed')
    m=materials.validate(p,admission,config)
    if m['domain']!=domain or m['base_task_id']!=base_task_id or m['repair_id']!=binding['repair_id'] or m['initial_sha256']!=binding['initial_sha256']:
        raise ValueError('Repair/base identity changed')
    return p,m


def bind(starter,admission,config):
    p=Path(starter).resolve();m=materials.validate(p,admission,config)
    b=dict(starter=str(p),manifest_sha256=sha(p/'manifest.json'),repair_id=m['repair_id'],initial_sha256=m['initial_sha256'])
    resolve(b,m['domain'],admission,config,m['base_task_id']);return b
