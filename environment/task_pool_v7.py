"""Current pool with qualified shared-bank admission consumers.

Historical records retain their previous consumers and quality-review gates.
The new admission profile requires its own actual consumer qualification.
"""
import argparse,json,tempfile
from pathlib import Path
from environment.task_pool_v6 import query as historical_query
from environment.task_pool_v4 import active_holds,REVIEWS
from environment.material_domains_v4 import DOMAINS,load
from environment.material_consumer_qualification_v4 import validate as validate_consumer
from environment.register_backend_v2 import read,sha


def query(index):
    plan=read(index)
    if set(plan)!={'schema','entries'} or plan['schema']!='qualified-task-pool-index-v7':
        raise ValueError('Unsupported pool index')
    rows=[];withheld=[];seen=set();matched=0
    for entry in plan['entries']:
        if not isinstance(entry,dict) or set(entry) not in ({'admission','config'},{'admission','config','consumer_qualification'}):
            raise ValueError('Explicit source-bound pool entry required')
        path,config=Path(entry['admission']),Path(entry['config'])
        schema=read(path).get('schema')
        domains=[d for d,(_,_,s) in DOMAINS.items() if s==schema]
        if domains:
            domain=domains[0]
            if 'consumer_qualification' not in entry:raise ValueError('New domain requires actual consumer qualification')
            a=load(domain).validate(path,config);q=Path(entry['consumer_qualification'])
            validate_consumer(q,config,domain)
            package=Path(a['package']);c=read(package/'contract.json')
            row=dict(task_id=a['task_id'],family=read(package/'task.json')['family'],domain=domain,
                capabilities=['apb4_slave','exact_address_decode','byte_strobes','idle_reset','exact_access_waits']+sorted({r['access'] for r in c['registers']}),
                admission=str(path.resolve()),admission_sha256=sha(path),config=str(config.resolve()),config_sha256=sha(config),
                package_manifest_sha256=a['package_manifest_sha256'],initial_sha256=sha(package/'workspace/bridge.sv'),
                deliverable='bridge.sv',task_form='rtl_implementation',runner='environment.native_tools.run_material_v4',
                consumer_qualification=str(q.resolve()),consumer_qualification_sha256=sha(q),
                submission_language=a['language'],status='source_matched_runnable',difficulty='not_inferred_from_admission')
            holds=active_holds(domain)
            if holds:withheld.append(dict(row,status='quality_review_suspended',review_ids=[h['id'] for h in holds]))
            else:rows.append(row)
        else:
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/'index.json';p.write_text(json.dumps(dict(schema='qualified-task-pool-index-v6',entries=[entry])))
                old=historical_query(p)
            rows+=old['tasks'];withheld+=old['withheld']
            row=(old['tasks']+old['withheld'])[0]
        if row['task_id'] in seen:raise ValueError('Duplicate task identity: verifier versions are not new tasks')
        seen.add(row['task_id']);matched+=1
    return dict(schema='qualified-task-pool-v7',source_matched_count=matched,count=len(rows),tasks=rows,
                withheld=withheld,quality_reviews_sha256=sha(REVIEWS))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('index');a=p.parse_args();print(json.dumps(query(a.index),indent=2))
