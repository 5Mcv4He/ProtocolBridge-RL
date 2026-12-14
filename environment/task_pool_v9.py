"""Extend v8 with routed bridges. Require a real native mechanism receipt."""
import argparse
import json
import tempfile
from pathlib import Path

from environment.ahb_router_admission_v1 import DOMAIN, SCHEMA, validate, read, require, sha
from environment.material_consumer_qualification_v6 import validate as sdk_check
from environment.task_pool_v4 import active_holds, REVIEWS
from environment.task_pool_v8 import query as historical_query


def routed(entry):
    require(set(entry) == {'admission','config','consumer_qualification'}, 'SDK proof required')
    path, config, proof = (Path(entry[k]).resolve() for k in ('admission','config','consumer_qualification'))
    a = validate(path, config)
    sdk_check(proof, config, DOMAIN)
    package = Path(a['package'])
    c = read(package/'contract.json')
    capabilities = ['ahb_lite_slave','apb4_master','address_data_phase','exact_aperture',
                    'two_cycle_error','reset_cancellation','target_switch','per_target_readback',
                    'targets_%d'%len(c['windows']),
                    'byte_lanes' if c['transfer_bytes']==[1,2,4] else 'word_only']
    row = dict(task_id=a['task_id'], family=a['family'], domain=DOMAIN, capabilities=capabilities,
               admission=str(path), admission_sha256=sha(path), config=str(config), config_sha256=sha(config),
               package_manifest_sha256=a['package_manifest_sha256'],initial_sha256=sha(package/'workspace/bridge.sv'),
               deliverable='bridge.sv', task_form='rtl_implementation', runner='environment.native_tools.run_material_v6',
               consumer_qualification=str(proof), consumer_qualification_sha256=sha(proof),
               status='source_matched_runnable', difficulty='not_inferred_from_admission')
    holds = active_holds(DOMAIN) + active_holds('ahb_to_apb_v1')
    if holds:
        row.update(status='quality_review_suspended',review_ids=sorted({h['id'] for h in holds}))
    return row


def query(index):
    plan = read(index)
    require(set(plan)=={'schema','entries'} and plan['schema']=='qualified-task-pool-index-v9'
            and isinstance(plan['entries'],list), 'Exact pool index required')
    tasks, withheld, old = [], [], []
    for entry in plan['entries']:
        if read(entry['admission']).get('schema') == SCHEMA:
            row = routed(entry)
            (tasks if row['status']=='source_matched_runnable' else withheld).append(row)
        else:
            old.append(entry)
    if old:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'index.json'
            p.write_text(json.dumps(dict(schema='qualified-task-pool-index-v8',entries=old)))
            previous = historical_query(p)
        tasks.extend(previous['tasks'])
        withheld.extend(previous['withheld'])
    require(len({r['task_id'] for r in tasks+withheld})==len(plan['entries']), 'Duplicate or missing task')
    return dict(schema='qualified-task-pool-v9',source_matched_count=len(plan['entries']),count=len(tasks),
                tasks=tasks,withheld=withheld,quality_reviews_sha256=sha(REVIEWS))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('index')
    print(json.dumps(query(ap.parse_args().index),indent=2))
