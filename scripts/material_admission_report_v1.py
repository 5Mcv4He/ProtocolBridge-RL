"""Curate a completed, independently replayed material batch and extend a pool.

Inputs and the new pool index are private. Output uses explicit field allowlists;
no deployment paths, private stimuli, full logs or commercial sources are copied.
This is reporting, not a new gate, compiler cache or reward-result inheritance.
"""
import argparse,json
from pathlib import Path
from environment.material_admission_batch_v1 import ADAPTERS
from environment.task_pool_v5 import query
from environment.frozen_eda_job_v1 import sha,save
from scripts.audit_material_batch_v1 import audit

POOL_FIELDS=('task_id','family','domain','capabilities','admission_sha256','config_sha256','package_manifest_sha256','initial_sha256','deliverable','task_form','runner','consumer_qualification_sha256','status','difficulty')
TOOL_FIELDS=('vcs','vip','uvm','python','harness')

def read(p):return json.loads(Path(p).read_text())


def report(planfile,runs,base_index,next_index,out):
    planfile,runs,base_index,next_index,out=map(Path,(planfile,runs,base_index,next_index,out))
    if out.exists() or next_index.exists():raise ValueError('Preserve previously published reports and pool indices')
    checked=audit(planfile,runs);plan=read(planfile);old=query(base_index);entries=list(read(base_index)['entries']);records=[]
    for i,row in enumerate(plan['instances']):
        d=runs/('instance-%02d'%i);a=ADAPTERS[row['domain']].validate(d/'admission.json',row['config']);r=read(d/'receipt.json');control=a['control_audit']
        qualifiers={x['consumer_qualification'] for x in old['tasks'] if x.get('domain')==row['domain'] and x['config_sha256']==row['config_sha256']}
        if len(qualifiers)!=1:raise ValueError('One existing exact-domain/configuration consumer qualification required')
        entries.append(dict(admission=str((d/'admission.json').resolve()),config=row['config'],consumer_qualification=qualifiers.pop()))
        if row['domain']=='apb_register_v2':
            positive=control['positive_controls'];negative=control['negative_controls']
            activity={k:control[k] for k in ('positive_transfers_each','positive_resets_each','positive_wait_edges_each','post_update_reset_samples_each','required_bins')}
        else:
            m=read(Path(a['package'])/'manifest.json');positive=sum(x['positive'] for x in m['controls']);negative=len(m['controls'])-positive
            activity={'runs':[dict(control=x['name'],reset_phase=x['reset_phase'],pipeline=x['pipeline'],verdict=x['verdict']) for x in control['rows']]}
        toolchain=control.get('observed_toolchain') or read(a['runtime_qualification'])['toolchain']
        records.append(dict(task_id=a['task_id'],domain=row['domain'],contract=read(Path(a['package'])/'contract.json'),manifest_sha256=a['package_manifest_sha256'],admission_sha256=sha(d/'admission.json'),evidence_sha256=sha(d/'evidence.tgz'),positive_controls=positive,negative_controls=negative,activity=activity,cost=r['cost'],execution_seconds=r['execution_seconds'],toolchain={k:toolchain[k] for k in TOOL_FIELDS if k in toolchain},status='source_matched_runnable',model_trials=0))
    save(next_index,dict(schema='qualified-task-pool-index-v5',entries=entries));pool=query(next_index)
    if pool['count']!=old['count']+len(records):raise ValueError('New instances did not all enter the source-matched runnable pool')
    out.mkdir(parents=True,exist_ok=False)
    save(out/'results.json',dict(schema='crossdomain-industrial-admission-results-v1',selected=len(records),started=len(records),admitted=len(records),new_model_trials=0,records=records,execution_seconds=checked['execution_seconds'],compile_count=checked['compile_count'],simulation_count=checked['simulation_count'],raw_plan_sha256=sha(planfile),scope='Each instance has fresh full industrial controls; shared mechanism qualification reused only under exact matching sources.'))
    save(out/'offline-audit.json',checked)
    save(out/'protocol.json',dict(schema='crossdomain-industrial-admission-protocol-v1',sources=plan['sources'],ordered_task_ids=[r['task_id'] for r in records],limits=plan['limits'],selection_reason=plan['selection_reason'],common_qualification_reuse='Identical qualified domain/session/native consumer; no instance result inheritance',workload='Full domain control banks; zero model calls'))
    save(out/'pool.json',dict(schema='curated-task-pool-snapshot-v1',count=pool['count'],source_matched_count=pool['source_matched_count'],tasks=[{k:r[k] for k in POOL_FIELDS if k in r} for r in pool['tasks']],withheld_count=len(pool['withheld']),index_sha256=sha(next_index),quality_reviews_sha256=pool['quality_reviews_sha256']))
    save(out/'manifest.json',dict(schema='crossdomain-instance-admission-evidence-v1',files={p.name:sha(p) for p in out.iterdir() if p.is_file()},reporter_sha256=sha(__file__),scope='Complete offline replay and source-matched pool. Private deployment and stimulus contents omitted.',model_calls=0,new_eda_calls=0))
    return dict(admitted=len(records),pool=pool['count'],execution_seconds=checked['execution_seconds'])

if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('plan','runs','base_index','next_index','out'):a.add_argument(n)
    p=a.parse_args();print(json.dumps(report(p.plan,p.runs,p.base_index,p.next_index,p.out)))
