"""Add qualified AHB shared-bank instances without changing historical pools."""
import argparse,json,tempfile
from pathlib import Path
from environment.task_pool_v7 import query as historical_query
from environment.task_pool_v4 import active_holds,REVIEWS
from environment.material_domains_v5 import DOMAINS,load
from environment.material_consumer_qualification_v5 import validate as consumer_check
from environment.ahb_backend_v1 import read,sha


def query(index):
    plan=read(index)
    if set(plan)!={'schema','entries'} or plan['schema']!='qualified-task-pool-index-v8':raise ValueError('Exact pool index required')
    rows=[];withheld=[];seen=set()
    for entry in plan['entries']:
        if not isinstance(entry,dict) or set(entry) not in ({'admission','config'},{'admission','config','consumer_qualification'}):raise ValueError('Explicit task provenance required')
        path,config=Path(entry['admission']),Path(entry['config']);schema=read(path).get('schema')
        if schema=='ahb-banked-admission-v1':
            domain='ahb_to_apb_banked_v1'
            if 'consumer_qualification' not in entry:raise ValueError('Actual consumer qualification required')
            a=load(domain).validate(path,config);q=Path(entry['consumer_qualification']);consumer_check(q,config,domain)
            package=Path(a['package']);c=read(package/'contract.json')
            row=dict(task_id=a['task_id'],family=a['family'],domain=domain,
                capabilities=['ahb_lite_slave','apb4_master','address_data_phase','exact_aperture','two_cycle_error','reset_cancellation']+(['byte_lanes'] if c['transfer_bytes']==[1,2,4] else ['word_only']),
                admission=str(path.resolve()),admission_sha256=sha(path),config=str(config.resolve()),config_sha256=sha(config),
                package_manifest_sha256=a['package_manifest_sha256'],initial_sha256=sha(package/'workspace/bridge.sv'),
                deliverable='bridge.sv',task_form='rtl_implementation',runner='environment.native_tools.run_material_v5',
                consumer_qualification=str(q.resolve()),consumer_qualification_sha256=sha(q),status='source_matched_runnable',difficulty='not_inferred_from_admission')
            holds=active_holds(domain)+active_holds('ahb_to_apb_v1')
            if holds:withheld.append(dict(row,status='quality_review_suspended',review_ids=sorted({h['id'] for h in holds})))
            else:rows.append(row)
        else:
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/'index.json';p.write_text(json.dumps(dict(schema='qualified-task-pool-index-v7',entries=[entry])))
                old=historical_query(p)
            rows+=old['tasks'];withheld+=old['withheld'];row=(old['tasks']+old['withheld'])[0]
        if row['task_id'] in seen:raise ValueError('Duplicate task identity')
        seen.add(row['task_id'])
    return dict(schema='qualified-task-pool-v8',source_matched_count=len(seen),count=len(rows),tasks=rows,withheld=withheld,quality_reviews_sha256=sha(REVIEWS))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('index');a=p.parse_args();print(json.dumps(query(a.index),indent=2))
