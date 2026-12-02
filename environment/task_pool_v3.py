"""Query admitted tasks, requiring actual qualification for the new consumer.

Old entries retain their frozen runners and validators. New material entries
add an explicit consumer qualification; task admission alone is insufficient.
"""
import argparse
import json
import tempfile
from pathlib import Path
from environment.task_pool_v2 import query as legacy_query
from environment.material_domains_v1 import DOMAINS,load
from environment.material_consumer_qualification_v1 import validate as validate_consumer
from environment.ahb_backend_v1 import read,sha


def query(index):
    plan=read(index)
    if set(plan)!={'schema','entries'} or plan['schema']!='qualified-task-pool-index-v3':
        raise ValueError('Unsupported pool index')
    rows=[];seen=set()
    for entry in plan['entries']:
        if not isinstance(entry,dict) or set(entry) not in ({'admission','config'},{'admission','config','consumer_qualification'}):
            raise ValueError('Explicit admission/configuration and optional consumer qualification required')
        path,config=Path(entry['admission']),Path(entry['config'])
        if 'consumer_qualification' in entry:
            schema=read(path).get('schema')
            matches=[d for d,(_,_,s) in DOMAINS.items() if s==schema]
            if len(matches)!=1:raise ValueError('Unsupported material domain')
            domain=matches[0];a=load(domain).validate(path,config)
            q=Path(entry['consumer_qualification']);validate_consumer(q,config,domain)
            package=Path(a['package']);c=read(package/'contract.json')
            if domain=='ahb_to_apb_v1':
                capabilities=['ahb_lite_slave','apb4_master','address_data_phase_identity','local_address_translation',
                    'two_cycle_error_response','reset_cancellation','completed_write_preservation']
                capabilities+=['byte_strobes'] if c['transfer_bytes']==[1,2,4] else ['unsupported_narrow_rejection']
                family=a['family']
            else:
                family=read(package/'task.json')['family']
                capabilities=['apb4_slave','exact_address_decode','byte_strobes','idle_reset','exact_access_waits']+sorted({r['access'] for r in c['registers']})
            row=dict(task_id=a['task_id'],family=family,domain=domain,capabilities=capabilities,
                admission=str(path.resolve()),admission_sha256=sha(path),config=str(config.resolve()),config_sha256=sha(config),
                package_manifest_sha256=a['package_manifest_sha256'],initial_sha256=sha(package/'workspace/bridge.sv'),
                deliverable='bridge.sv',task_form='rtl_implementation',runner='environment.native_tools.run_material_v1',
                consumer_qualification=str(q.resolve()),consumer_qualification_sha256=sha(q),
                status='source_matched_runnable',difficulty='not_inferred_from_admission')
        else:
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/'index.json';p.write_text(json.dumps(dict(schema='qualified-task-pool-index-v2',entries=[entry])))
                row=legacy_query(p)['tasks'][0]
            row=dict(row,config=str(config.resolve()),consumer='historical_frozen_runner')
        if row['task_id'] in seen:raise ValueError('Duplicate task identity; do not count consumer versions as tasks')
        seen.add(row['task_id']);rows.append(row)
    return dict(schema='qualified-task-pool-v3',count=len(rows),tasks=rows)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('index');a=p.parse_args();print(json.dumps(query(a.index),indent=2))
