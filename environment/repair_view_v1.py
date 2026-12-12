"""Explicit repair starting materials over an unchanged admitted contract.

Only the two solver files change. The backend, role inputs and terminal
predicate still belong to the independently admitted base task. This is not a
new functional contract and does not inherit a model result.
"""
from pathlib import Path
from task_families import material_repair_v1 as materials
from environment.frozen_eda_job_v1 import sha

ROOT = Path(__file__).resolve().parents[1]
SOURCES = sorted(set(materials.SOURCES + ['environment/repair_view_v1.py']))
FIELDS = {'starter', 'manifest_sha256', 'repair_id', 'initial_sha256'}


def resolve(binding, domain, admission, config, base_task_id):
    if domain != 'apb_register_v2':
        raise ValueError('Only corrected register repair views are qualified here')
    if not isinstance(binding, dict) or set(binding) != FIELDS:
        raise ValueError('Exact repair binding required')
    package = Path(binding['starter'])
    if sha(package / 'manifest.json') != binding['manifest_sha256']:
        raise ValueError('Repair manifest changed')
    meta = materials.validate(package, admission, config)
    if (meta['domain'] != domain or meta['base_task_id'] != base_task_id
            or meta['repair_id'] != binding['repair_id']
            or meta['initial_sha256'] != binding['initial_sha256']):
        raise ValueError('Repair identity or witnessed initial candidate differs')
    return package, meta


def bind(starter, admission, config):
    p = Path(starter).resolve()
    m = materials.validate(p, admission, config)
    value = dict(starter=str(p), manifest_sha256=sha(p / 'manifest.json'),
                 repair_id=m['repair_id'], initial_sha256=m['initial_sha256'])
    resolve(value, m['domain'], admission, config, m['base_task_id'])
    return value
