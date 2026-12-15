"""Freeze the three independent input roles once per source-qualified package."""
from pathlib import Path
import json
import secrets
import subprocess
import sys

from environment import (ahb_consumer_v3, ahb_router_backend_v1, composed_backend_v1,
                         package_backend_v2, register_backend_v3, register_inputs_v1)
from task_families.ahb_to_apb_v1 import grade_inputs
from .episode import read, sha, save
from .transport import require

REGISTER='environment.native_tools.run_material_v4'
SINGLE='environment.ahb_consumer_v3'
ROUTED='environment.native_tools.run_material_v6'
COMPOSED='environment.native_tools.run_composed_v1'
ROUTER='environment.native_tools.run_package_v2'
BACKENDS = {REGISTER:register_backend_v3.Backend, SINGLE:ahb_consumer_v3.backend,
            ROUTED:ahb_router_backend_v1.Backend, ROUTER:package_backend_v2.Backend,
            COMPOSED:composed_backend_v1.Backend}
ROLES = ('public','terminal','heldout')


def package(row):
    # The caller must obtain row from a fresh trusted task_pool_v13 query.
    require(sha(row['admission'])==row['admission_sha256'] and sha(row['config'])==row['config_sha256'],
            'Changed admission or configuration')
    root = Path(read(Path(row['admission']))['package'])
    name = 'family-manifest.json' if row['runner'] in (ROUTER,COMPOSED) else 'manifest.json'
    require(sha(root/name)==row['package_manifest_sha256'],'Changed package')
    return root


def freeze(row, directory):
    root = package(row)
    profile = row['runner']
    require(profile in BACKENDS,'Unsupported role generator')
    seeds = dict(zip(ROLES,secrets.SystemRandom().sample(range(2**31),3)))
    if profile in (ROUTER,COMPOSED):
        script = 'package_inputs.py' if profile==ROUTER else 'composed_inputs_v1.py'
        values = json.loads(subprocess.check_output([sys.executable,'-I',str(Path('environment',script).resolve()),
                                                   json.dumps(seeds)],cwd=root,timeout=60))
    else:
        derive = {SINGLE:grade_inputs.derive,REGISTER:register_inputs_v1.derive,
                  ROUTED:ahb_router_backend_v1.derive}[profile]
        values = derive(read(root/'contract.json'),seeds)
    require(set(values)==set(ROLES),'Missing role')
    directory.mkdir(parents=True,exist_ok=False)
    inputs = {}
    for role,value in values.items():
        path = directory/(role+'.json')
        save(path,value)
        inputs[role] = str(path.resolve())
    result = dict(seeds=seeds,inputs=inputs,input_sha256={k:sha(v) for k,v in inputs.items()},
                  admission=row['admission_sha256'])
    save(directory/'inputs.json',result)
    return result


def bind_material(row, frozen):
    profile = row['runner']
    root = package(row)
    b = BACKENDS[profile](root,row['package_manifest_sha256'],row['config'],frozen['inputs'],frozen['seeds'])
    require(frozen['admission']==row['admission_sha256'] and b.input_sha256==frozen['input_sha256']
            and sha(b.taskdir/'workspace'/row['deliverable'])==row['initial_sha256']
            and b.task['task_id']==row['task_id'],'Wrong material')
    return b
