"""Publish source-audited batch costs and extend a qualified pool, without regrading.

Group-level costs are counted once. Each member retains its full concrete
control evidence. Output is whitelisted; private paths, vectors and raw logs
stay in the original local archives.
"""
import argparse
import tempfile
from pathlib import Path
from environment.material_batch_banked_v1 import audit,read,sha,save
from environment.task_pool_v6 import query
from scripts.material_admission_report_v1 import POOL_FIELDS, TOOL_FIELDS

RUNNERS={'apb_register_v2':'environment.native_tools.run_material_v3',
         'ahb_to_apb_v1':'environment.native_tools.run_material_v1'}


def verdict(value):
    fields=('reward','category','verification_complete','checked','resets','waits',
            'observed_bins','post_update_reset_samples','wait_bins','response_contrast_addresses','phase_overlaps')
    result={k:value[k] for k in fields if k in value}
    if 'activity' in value:
        result['activity']={k:value['activity'][k] for k in ('requests','apb_transfers','errors','wait_edges') if k in value['activity']}
    return result


def report(planfile,runs,base_index,next_index,out):
    planfile,runs,base_index,next_index,out=map(Path,(planfile,runs,base_index,next_index,out))
    if out.exists() or next_index.exists():raise ValueError('Preserve existing publication and pool')
    checked=audit(planfile,runs);plan=read(planfile);result=read(runs/'result.json')
    old=query(base_index);entries=list(read(base_index)['entries']);records=[];costs=[]
    for group in result['groups']:
        domain=group['domain'];costs.append(dict(group_index=group['group_index'],domain=domain,
            task_ids=[a['task_id'] for a in group['admissions']],archive_sha256=group['archive_sha256'],
            execution_seconds=group['execution_seconds'],cost=group['cost']))
        for member in group['admissions']:
            row=plan['instances'][member['index']];path=Path(member['file']);a=read(path)
            qualifiers={x['consumer_qualification'] for x in old['tasks']
                if x.get('domain')==domain and x['config_sha256']==row['config_sha256'] and x['runner']==RUNNERS[domain]}
            if len(qualifiers)!=1:raise ValueError('One matching actual consumer profile required')
            entries.append(dict(admission=str(path.resolve()),config=row['config'],consumer_qualification=qualifiers.pop()))
            if domain=='apb_register_v2':
                positive=a['positive_controls'];negative=a['negative_controls']
                activity=[dict({k:x[k] for k in ('source','source_sha256','input_sha256','positive')},outcome=verdict(x['outcome'])) for x in a['controls']]
                toolchain=read(a['runtime'])['toolchain']
            else:
                meta=read(Path(a['package'])/'manifest.json');positive=sum(x['positive'] for x in meta['controls']);negative=len(meta['controls'])-positive
                activity=[dict(control=x['name'],source_sha256=x['source_sha256'],reset_phase=x['reset_phase'],pipeline=x['pipeline'],verdict=verdict(x['verdict'])) for x in a['control_audit']['rows']]
                toolchain=read(a['runtime_qualification'])['toolchain']
            records.append(dict(task_id=a['task_id'],domain=domain,contract=read(Path(a['package'])/'contract.json'),
                package_manifest_sha256=a['package_manifest_sha256'],admission_sha256=sha(path),
                group_index=group['group_index'],positive_controls=positive,negative_controls=negative,
                activity=activity,toolchain={k:toolchain[k] for k in TOOL_FIELDS if k in toolchain},
                status='source_matched_runnable',model_trials=0))
    index=dict(schema='qualified-task-pool-index-v6',entries=entries)
    # Qualify before creating a persistent index. A failed query must not leave
    # a new index that looks like a completed publication.
    with tempfile.TemporaryDirectory() as tmp:
        pending=Path(tmp)/'index.json';save(pending,index);pool=query(pending)
    if pool['count']!=old['count']+len(records):raise ValueError('New concrete instances did not all enter the pool')
    next_index.parent.mkdir(parents=True,exist_ok=True)
    with next_index.open('x') as f:
        import json
        json.dump(index,f,indent=2);f.write('\n')
    out.mkdir(parents=True,exist_ok=False)
    save(out/'results.json',dict(schema='banked-crossdomain-public-results-v1',selected=len(plan['instances']),
        started=len(records),admitted=len(records),records=records,group_costs=costs,
        cost=checked['cost'],execution_seconds=checked['execution_seconds'],model_calls=0,
        raw_plan_sha256=sha(planfile),scope='Complete instance controls; costs counted once per actual execution group, never allocated as measured per-task costs.'))
    save(out/'offline-audit.json',checked)
    save(out/'protocol.json',dict(schema='banked-crossdomain-public-protocol-v1',sources=plan['sources'],
        limits=plan['limits'],selection_reason=plan['selection_reason'],groups=plan['groups'],
        ordered_task_ids=[read(Path(r['package'])/'contract.json')['task_id'] for r in plan['instances']],
        reusable='Exact qualified runtime and consumer; every concrete instance executes its full controls.',
        budget_semantics='Accumulated remote execution budget checked before launch with an 1800-second reserve; not a hard whole-batch wall-time kill timer. Existing domain command timeouts remain unchanged.',
        model_calls=0))
    save(out/'pool.json',dict(schema='curated-task-pool-snapshot-v6',count=pool['count'],
        source_matched_count=pool['source_matched_count'],tasks=[{k:r[k] for k in POOL_FIELDS if k in r} for r in pool['tasks']],
        withheld_count=len(pool['withheld']),index_sha256=sha(next_index),quality_reviews_sha256=pool['quality_reviews_sha256']))
    save(out/'manifest.json',dict(schema='banked-crossdomain-public-evidence-v1',files={p.name:sha(p) for p in out.iterdir() if p.is_file()},
        reporter_sha256=sha(__file__),new_eda_calls=0,model_calls=0,
        scope='Offline source/evidence replay and source-matched pool; no private stimuli, deployment details or raw logs.'))
    return dict(admitted=len(records),pool_count=pool['count'],execution_seconds=checked['execution_seconds'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('planfile','runs','base_index','next_index','out'):p.add_argument(n)
    print(report(**vars(p.parse_args())))
