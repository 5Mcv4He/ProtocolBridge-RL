"""Sequential, resumable concrete-instance admission for two qualified domains.

Reuses existing semantic controls and admission rules. A deployment handle is
written before launch; resume only collects that handle. No Task-ID dispatch,
model requests, result inheritance, or automatic replacement of rejected rows.
Plans and raw evidence belong in trusted private storage.
"""
import argparse, hashlib, json, re, shlex, time
from pathlib import Path
from environment.frozen_eda_job_v1 import Transport, sha, save
from task_families.production_lock import exclusive
from task_families.material_batch_v1 import material_check, semantic_key, ROOT
from environment import register_admission_v2 as register, ahb_admission_v1 as ahb
from task_families.apb_register_v2.generate import DEPENDENCIES
from task_families.ahb_to_apb_v1.instance_controls import SOURCES as AHB_SOURCES, AUX_SOURCES
from task_families.ahb_to_apb_v1.grade_inputs import derive

ADAPTERS={'apb_register_v2':register,'ahb_to_apb_v1':ahb}
SOURCES=sorted(set(register.RECEIPT_SOURCES+ahb.RECEIPT_SOURCES+list(DEPENDENCIES)+[
    'environment/material_admission_batch_v1.py','environment/frozen_eda_job_v1.py',
    'environment/durable_job.py','task_families/material_batch_v1.py','task_families/production_lock.py']))


def read(p):return json.loads(Path(p).read_text())
def digest(raw):return hashlib.sha256(raw).hexdigest()
def encode(value):return (json.dumps(value,indent=2)+'\n').encode()


def validate(plan):
    if set(plan)!={'schema','sources','instances','limits','selection_reason'} or plan['schema']!='material-admission-batch-v1':
        raise ValueError('Exact admission batch plan required')
    if plan['sources']!={n:sha(ROOT/n) for n in SOURCES}:raise ValueError('Changed or incomplete batch dependencies')
    limits=plan['limits']
    if (set(limits)!={'max_instances','max_seconds','commercial_concurrency','model_calls','prune_completed_builds'}
            or type(limits['max_instances'])!=int or not 1<=len(plan['instances'])<=limits['max_instances']<=40
            or type(limits['max_seconds'])!=int or not 1800<=limits['max_seconds']<=14400
            or limits['commercial_concurrency']!=1 or limits['model_calls']!=0
            or type(limits['prune_completed_builds'])!=bool):raise ValueError('Explicit bounded sequential execution required')
    if not isinstance(plan['selection_reason'],str) or not plan['selection_reason'].strip():raise ValueError('Predeclared selection required')
    ids=set();keys=set()
    for row in plan['instances']:
        if set(row)!={'domain','package','manifest_sha256','config','config_sha256','runtime','runtime_sha256','engineering_change'}:
            raise ValueError('Exact instance binding required')
        adapter=ADAPTERS.get(row['domain'])
        if adapter is None:raise ValueError('Unsupported qualified domain')
        c=read(Path(row['package'])/'contract.json');key=semantic_key(row['domain'],c)
        if c['task_id'] in ids or key in keys:raise ValueError('Duplicate concrete instance')
        ids.add(c['task_id']);keys.add(key)
        if (material_check(row['domain'],c,row['package'])!=row['manifest_sha256']
                or sha(row['config'])!=row['config_sha256'] or sha(row['runtime'])!=row['runtime_sha256']):
            raise ValueError('Material, configuration or runtime binding changed')
        adapter.runtime_check(row['runtime'],row['config'])
    return plan


def deployment(row):
    """Exactly the existing audited invocation, with no changes to DUT/checker."""
    package=Path(row['package']);cfg=read(row['config'])
    files={'materials/'+str(p.relative_to(package)):p.read_bytes() for p in package.rglob('*') if p.is_file()}
    if row['domain']=='apb_register_v2':
        names=list(DEPENDENCIES)+['environment/register_instance_controls_v2.py','environment/durable_job.py']
        files['config.json']=encode({k:cfg[k] for k in ('eda_env_script','apb_vip_root')})
        module='environment.register_instance_controls_v2';args=['materials','controls','config.json','--max-seconds','1800']
        artifacts=['materials','controls','config.json'];relative_evidence='.'
    elif row['domain']=='ahb_to_apb_v1':
        names=['task_families/ahb_to_apb_v1/'+n for n in AHB_SOURCES]+list(AUX_SOURCES)+['environment/durable_job.py']
        value=derive(read(package/'contract.json'),dict(public=101,terminal=211,heldout=307))['public']
        files['input.json']=encode(value);files['config.json']=encode({k:cfg[k] for k in ('eda_env_script','ahb','apb')})
        module='task_families.ahb_to_apb_v1.instance_controls'
        args=['--package','materials','--input','input.json','--config','config.json','--out','qualification']
        artifacts=['materials','input.json','config.json','qualification'];relative_evidence='qualification'
    else:raise ValueError('Unsupported domain')
    files.update({n:(ROOT/n).read_bytes() for n in names})
    return files,module,args,artifacts,relative_evidence


def verify_request(directory,files,module,args,identity):
    d=Path(directory);request=read(d/'deployment.json')['request']
    expected=dict(schema='frozen-engineering-job-v1',identity=identity,module=module,args=args,files={n:digest(v) for n,v in files.items()})
    if request!=expected:raise ValueError('Existing deployment differs; never relaunch or overwrite')
    if (d/'evidence').exists():
        if read(d/'evidence/request.json')!=request:raise ValueError('Collected request differs')
        for n in ('config.json','input.json'):
            if n in files and (d/'evidence'/n).read_bytes()!=files[n]:raise ValueError('Executed input differs')


def prune(t,d):
    """Remove only completed rebuildable directories after archive verification."""
    d=Path(d);release=read(d/'deployment.json')['release'];job=read(d/'job.json')
    if job.get('status')!='finished' or job.get('exit_code')!=0:raise ValueError('Cannot prune incomplete execution')
    # collect() already checked the release namespace and archive digest.
    prefix=t.cfg['remote_root']+'/engineering-job-'
    if not release.startswith(prefix) or not re.fullmatch('[0-9a-f]{32}',release[len(prefix):]):raise ValueError('Unexpected cleanup namespace')
    archive=sha(d/'evidence.tgz')
    code="""import hashlib,json,shutil
from pathlib import Path
r=Path(%r);s=json.loads((r/'.jobs/grade/state.json').read_text())
assert s==%r and s['status']=='finished' and s['exit_code']==0
assert hashlib.sha256((r/'evidence.tgz').read_bytes()).hexdigest()==%r
paths=list((r/'controls').glob('control-*/build'))+list((r/'qualification/controls').glob('build'))
removed=[]
for p in paths:
 assert not p.is_symlink() and r.resolve() in p.resolve().parents
 shutil.rmtree(str(p));removed.append(str(p.relative_to(r)))
print(json.dumps(dict(removed=removed,archive_sha256=%r,free_bytes=shutil.disk_usage(str(r)).free)))
"""%(release,job,archive,archive)
    result=json.loads(t.remote('python3 -c '+shlex.quote(code),timeout=90))
    save(d/'build-cleanup.json',result)



def measured_cost(domain,evidence):
    evidence=Path(evidence)
    if domain=='apb_register_v2':
        results=[read(p) for p in sorted((evidence/'controls').glob('control-*/result.json'))]
        return dict(compile_count=sum('compile_exit' in r for r in results),simulation_count=sum('simulation_exit' in r for r in results),
                    compile_seconds=sum(r.get('compile_wall_seconds',0) for r in results),simulation_seconds=sum(r.get('simulation_wall_seconds',0) for r in results))
    r=read(evidence/'qualification/controls/result.json')
    return dict(compile_count=int('compile' in r),simulation_count=len(r.get('rows',[])),
                compile_seconds=r.get('compile',{}).get('wall_seconds',0),simulation_seconds=sum(x['wall_seconds'] for x in r.get('rows',[])))


def run(planfile,out):
    planfile,out=Path(planfile).resolve(),Path(out).resolve();plan=validate(read(planfile))
    with exclusive(out):
        frozen=out/'plan.json'
        if frozen.exists():
            if frozen.read_bytes()!=planfile.read_bytes():raise ValueError('Different resume plan')
        else:frozen.write_bytes(planfile.read_bytes())
        rows=[];used=0
        for i,row in enumerate(plan['instances']):
            d=out/('instance-%02d'%i);receipt=d/'receipt.json';adapter=ADAPTERS[row['domain']]
            identity=dict(role='material_instance_admission',plan_sha256=sha(frozen),index=i,domain=row['domain'],manifest_sha256=row['manifest_sha256'])
            files,module,args,artifacts,rel=deployment(row)
            if receipt.exists():
                r=read(receipt)
                if r['identity']!=identity:raise ValueError('Changed completed receipt')
                verify_request(d,files,module,args,identity)
                if r['status']=='admitted':
                    adapter.validate(d/'admission.json',row['config'])
                    if sha(d/'admission.json')!=r['admission_sha256'] or sha(d/'evidence.tgz')!=r['evidence_sha256']:raise ValueError('Completed evidence changed')
                rows.append(r);used+=r['execution_seconds']
                if r['status']!='admitted':break
                continue
            if used+1800>plan['limits']['max_seconds'] and not (d/'deployment.json').exists():
                save(out/'budget-stop.json',dict(before_index=i,used_execution_seconds=used));break
            d.mkdir(exist_ok=True);t=Transport(row['config']);start=time.monotonic()
            try:
                if (d/'deployment.json').exists():verify_request(d,files,module,args,identity)
                else:t.launch(files,module,args,d,identity)
                e,job,h=t.collect(d,artifacts,identity,max_wait=1900)
                verify_request(d,files,module,args,identity)
                r=dict(identity=identity,task_id=read(Path(row['package'])/'contract.json')['task_id'],domain=row['domain'],
                       execution_seconds=job['ended']-job['started'],evidence_sha256=h,model_calls=0)
                if job.get('exit_code')!=0:
                    r.update(status='qualification_incomplete_or_rejected',job_exit_code=job.get('exit_code'))
                else:
                    admission=d/'admission.json'
                    if admission.exists():adapter.validate(admission,row['config'])
                    else:adapter.admit(row['package'],e/rel,row['runtime'],row['config'],admission)
                    r.update(status='admitted',admission_sha256=sha(admission))
                r['cost']=measured_cost(row['domain'],e) if job.get('exit_code')==0 else None
                save(receipt,r);rows.append(r);used+=r['execution_seconds']
                if r['status']=='admitted' and plan['limits']['prune_completed_builds']:prune(t,d)
            except Exception as exc:
                # Observation errors do not imply job termination. Preserve the
                # exact handle; an explicit resume rechecks it, never restarts it.
                event=d/('observation-%d.json'%time.time_ns())
                save(event,dict(error_type=type(exc).__name__,local_observation_seconds=time.monotonic()-start,recovery='Resume exact existing deployment, inspect authoritative state'))
                raise
            print(json.dumps(dict(index=i,task_id=r['task_id'],status=r['status'],execution_seconds=r['execution_seconds'])),flush=True)
            save(out/'progress.json',rows)
            if r['status']!='admitted':break
        result=dict(schema='material-admission-batch-results-v1',requested=len(plan['instances']),records=rows,
                    admitted=sum(r['status']=='admitted' for r in rows),complete=len(rows)==len(plan['instances']),execution_seconds=used,model_calls=0)
        save(out/'result.json',result);return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('plan');p.add_argument('out');a=p.parse_args()
    print(json.dumps(run(a.plan,a.out),indent=2))
