"""Bounded cross-domain admission with qualified register control-bank grouping.

No task verdicts or arbitrary candidate binaries are cached. Register groups
execute complete concrete control sets; AHB delegates to its unchanged instance
controller. Recovery collects existing handles and never replaces failed jobs.
Costs belong to execution groups, not duplicated per-instance allocations.
"""
import argparse
import json
import shlex
from pathlib import Path
from environment import material_admission_batch_v1 as old
from environment import register_banked_admission_v1 as register
from verification_components.register_build_v2 import bank_job
from task_families.production_lock import exclusive
from task_families.material_batch_v1 import material_check, semantic_key, ROOT
from scripts.audit_material_batch_v1 import audit as audit_ahb

sha,read,save=old.sha,old.read,old.save
SOURCES=sorted(set(old.SOURCES+register.GATE_SOURCES+[
    'environment/material_batch_banked_v1.py',
    'verification_components/register_build_v2/bank_job.py',
    'verification_components/register_build_v2/bank_plan.py',
    'scripts/audit_material_batch_v1.py']))
FIELDS={'domain','package','manifest_sha256','config','config_sha256','runtime',
        'runtime_sha256','method','method_sha256','engineering_change'}


def control_count(row):
    if row['domain']!='apb_register_v2':return None
    m=read(Path(row['package'])/'task.json')
    return len(m['references'])+len(m['negative_controls'])


def groups(rows):
    """Stable packing within exact deployment/qualification boundaries."""
    registers=[];ahb=[]
    for i,row in enumerate(rows):
        if row['domain']=='ahb_to_apb_v1':ahb.append([i]);continue
        if row['domain']!='apb_register_v2':raise ValueError('Unsupported grouping domain')
        key=tuple(row[k] for k in ('config_sha256','runtime_sha256','method_sha256'))
        n=control_count(row)
        if not 1<=n<=48:raise ValueError('Control set outside qualified bank bound')
        if (registers and registers[-1]['key']==key and len(registers[-1]['indices'])<4
                and registers[-1]['controls']+n<=48):
            registers[-1]['indices'].append(i);registers[-1]['controls']+=n
        else:registers.append(dict(key=key,indices=[i],controls=n))
    # Interleave domains without relying on task-name semantics.
    r=[x['indices'] for x in registers];result=[]
    while r or ahb:
        if r:result.append(r.pop(0))
        if ahb:result.append(ahb.pop(0))
    return result


def validate(plan):
    if (set(plan)!={'schema','sources','instances','groups','limits','selection_reason'}
            or plan['schema']!='banked-crossdomain-admission-plan-v1'
            or plan['sources']!={n:sha(ROOT/n) for n in SOURCES}):
        raise ValueError('Exact frozen batch and dependencies required')
    limits=plan['limits']
    if (set(limits)!={'max_instances','max_seconds','commercial_concurrency','model_calls','prune_completed_builds'}
            or type(limits['max_instances'])!=int or not 1<=len(plan['instances'])<=limits['max_instances']<=40
            or type(limits['max_seconds'])!=int or not 1800<=limits['max_seconds']<=14400
            or limits['commercial_concurrency']!=1 or limits['model_calls']!=0
            or type(limits['prune_completed_builds'])!=bool
            or not isinstance(plan['selection_reason'],str) or not plan['selection_reason'].strip()):
        raise ValueError('Explicit resource and selection bounds required')
    seen=set();ids=set();qualified=set()
    for row in plan['instances']:
        if set(row)!=FIELDS or row['domain'] not in ('apb_register_v2','ahb_to_apb_v1'):
            raise ValueError('Unsupported instance profile')
        c=read(Path(row['package'])/'contract.json');key=semantic_key(row['domain'],c)
        if c['task_id'] in ids or key in seen:raise ValueError('Duplicate task or semantics')
        seen.add(key);ids.add(c['task_id'])
        if (material_check(row['domain'],c,row['package'])!=row['manifest_sha256']
                or sha(row['config'])!=row['config_sha256'] or sha(row['runtime'])!=row['runtime_sha256']
                or not isinstance(row['engineering_change'],str) or not row['engineering_change'].strip()):
            raise ValueError('Instance dependencies changed')
        if row['domain']=='apb_register_v2':
            if sha(row['method'])!=row['method_sha256']:raise ValueError('Method changed')
            qkey=('register',row['config_sha256'],row['runtime_sha256'],row['method_sha256'])
            if qkey not in qualified:
                register.method_check(row['method'],row['config']);register.runtime_check(row['runtime'],row['config']);qualified.add(qkey)
        else:
            if row['method'] is not None or row['method_sha256'] is not None:raise ValueError('AHB retains original instance qualification')
            qkey=('ahb',row['config_sha256'],row['runtime_sha256'])
            if qkey not in qualified:old.ahb.runtime_check(row['runtime'],row['config']);qualified.add(qkey)
    if plan['groups']!=groups(plan['instances']):raise ValueError('Frozen grouping differs')
    return plan


def child_plan(row):
    return dict(schema='material-admission-batch-v1',sources={n:sha(ROOT/n) for n in old.SOURCES},
        instances=[{k:v for k,v in row.items() if k not in ('method','method_sha256')}],
        limits=dict(max_instances=1,max_seconds=1800,commercial_concurrency=1,model_calls=0,prune_completed_builds=False),
        selection_reason='One frozen AHB member of bounded cross-domain banked batch.')


def inspect_group(plan,index,directory):
    """Offline replay. No remote call, new evaluation or inherited task verdict."""
    d=Path(directory);indices=plan['groups'][index];rows=[plan['instances'][i] for i in indices]
    domain=rows[0]['domain'];admissions=[]
    if domain=='apb_register_v2':
        report=register.execution(d/'job',rows[0]['config'])
        executed=read(d/'job/evidence/plan.json')
        if ([x['manifest_sha256'] for x in executed['packages']]!=[x['manifest_sha256'] for x in rows]
                or executed['seed']!=37 or executed['random_count']!=24):
            raise ValueError('Executed register group differs from frozen members or inputs')
        for j,row in enumerate(rows):
            p=d/('admission-%02d.json'%j);a=register.validate(p,row['config'])
            if (a['package_manifest_sha256']!=row['manifest_sha256'] or a['bank']!=str((d/'job').resolve())
                    or a['config_sha256']!=row['config_sha256'] or a['runtime_sha256']!=row['runtime_sha256']
                    or a['method_sha256']!=row['method_sha256']):
                raise ValueError('Wrong group instance or inherited execution')
            admissions.append(dict(index=indices[j],task_id=a['task_id'],file=str(p.resolve()),sha256=sha(p)))
        cost=dict(compile_count=report['actual_compiles'],simulation_count=report['actual_simulations'],
                  compile_seconds=report['compile_seconds'],simulation_seconds=report['simulation_seconds'])
        job=read(d/'job/job.json');archive=sha(d/'job/evidence.tgz')
    else:
        if read(d/'child-plan.json')!=child_plan(rows[0]):raise ValueError('AHB child plan changed')
        report=audit_ahb(d/'child-plan.json',d/'child')
        p=d/'child/instance-00/admission.json';a=old.ahb.validate(p,rows[0]['config'])
        if a['package_manifest_sha256']!=rows[0]['manifest_sha256']:raise ValueError('Wrong AHB member')
        admissions.append(dict(index=indices[0],task_id=a['task_id'],file=str(p.resolve()),sha256=sha(p)))
        cost={k:report[k] for k in ('compile_count','simulation_count','compile_seconds','simulation_seconds')}
        job=read(d/'child/instance-00/job.json');archive=sha(d/'child/instance-00/evidence.tgz')
    if job['status']!='finished' or job['exit_code']!=0:raise ValueError('Group not successfully completed')
    return dict(group_index=index,domain=domain,indices=indices,status='admitted',admissions=admissions,
        archive_sha256=archive,execution_seconds=job['ended']-job['started'],cost=cost,model_calls=0)


def prune_register(directory,config):
    d=Path(directory);t=old.Transport(config);deployment=read(d/'deployment.json');release=deployment['release'];job=read(d/'job.json')
    prefix=t.cfg['remote_root']+'/engineering-job-'
    if not release.startswith(prefix) or not old.re.fullmatch('[0-9a-f]{32}',release[len(prefix):]):raise ValueError('Wrong cleanup scope')
    archive=sha(d/'evidence.tgz')
    code="""import hashlib,json,shutil
from pathlib import Path
r=Path(%r);s=json.loads((r/'.jobs/grade/state.json').read_text())
assert s==%r and s['status']=='finished' and s['exit_code']==0
assert hashlib.sha256((r/'evidence.tgz').read_bytes()).hexdigest()==%r
p=r/'study/bank/build';assert not p.is_symlink() and r.resolve() in p.resolve().parents
removed=p.exists()
if removed:shutil.rmtree(str(p))
print(json.dumps(dict(removed=removed,archive_sha256=%r,free_bytes=shutil.disk_usage(str(r)).free)))
"""%(release,job,archive,archive)
    result=json.loads(t.remote('python3 -c '+shlex.quote(code),timeout=90));save(d/'build-cleanup.json',result)


def run(planfile,out):
    planfile,out=Path(planfile).resolve(),Path(out).resolve();plan=validate(read(planfile))
    with exclusive(out):
        frozen=out/'plan.json'
        if frozen.exists():
            if frozen.read_bytes()!=planfile.read_bytes():raise ValueError('Changed resume plan')
        else:frozen.write_bytes(planfile.read_bytes())
        completed=[];used=0
        for i,indices in enumerate(plan['groups']):
            d=out/('group-%02d'%i);receipt=d/'receipt.json';rows=[plan['instances'][j] for j in indices]
            if receipt.exists():
                r=inspect_group(plan,i,d)
                if read(receipt)!=r:raise ValueError('Completed group changed')
                completed.append(r);used+=r['execution_seconds'];save(out/'progress.json',completed);continue
            existing=(d/'job/deployment.json').exists() or (d/'child/instance-00/deployment.json').exists()
            if used+1800>plan['limits']['max_seconds'] and not existing:
                save(out/'budget-stop.json',dict(before_group=i,used_execution_seconds=used));break
            validate(plan);d.mkdir(exist_ok=True)
            # An observation failure leaves this group without a success receipt;
            # explicit resume uses the same deployment handle only.
            try:
                if rows[0]['domain']=='apb_register_v2':
                    if existing:bank_job.recover(rows[0]['config'],d/'job')
                    elif (d/'job').exists():raise ValueError('Unlaunched partial group retained for inspection')
                    else:bank_job.launch([r['package'] for r in rows],rows[0]['config'],d/'job')
                    for j,row in enumerate(rows):
                        p=d/('admission-%02d.json'%j)
                        if p.exists():register.validate(p,row['config'])
                        else:register.admit(row['package'],d/'job',row['method'],row['runtime'],row['config'],p)
                else:
                    p=d/'child-plan.json';value=child_plan(rows[0])
                    if p.exists():
                        if read(p)!=value:raise ValueError('Child plan changed')
                    else:save(p,value)
                    old.run(p,d/'child')
                r=inspect_group(plan,i,d);save(receipt,r)
            except Exception as exc:
                save(d/('observation-%d.json'%old.time.time_ns()),dict(error_type=type(exc).__name__,
                    recovery='Inspect authoritative existing handle; no replacement or automatic failure retry.'))
                raise
            completed.append(r);used+=r['execution_seconds'];save(out/'progress.json',completed)
            if plan['limits']['prune_completed_builds']:
                if rows[0]['domain']=='apb_register_v2':prune_register(d/'job',rows[0]['config'])
                else:old.prune(old.Transport(rows[0]['config']),d/'child/instance-00')
            print(json.dumps(dict(group=i,domain=r['domain'],admitted=len(r['admissions']),execution_seconds=r['execution_seconds'])),flush=True)
        result=dict(schema='banked-crossdomain-admission-results-v1',requested=len(plan['instances']),
            groups=completed,admitted=sum(len(r['admissions']) for r in completed),
            complete=len(completed)==len(plan['groups']),execution_seconds=used,model_calls=0)
        save(out/'result.json',result);return result


def audit(planfile,out):
    plan=validate(read(planfile));out=Path(out)
    if (out/'plan.json').read_bytes()!=Path(planfile).read_bytes():raise ValueError('Plan differs')
    rows=[inspect_group(plan,i,out/('group-%02d'%i)) for i in range(len(plan['groups']))]
    if any(read(out/('group-%02d'%i)/'receipt.json')!=r for i,r in enumerate(rows)):raise ValueError('Group receipt differs')
    result=dict(schema='banked-crossdomain-admission-results-v1',requested=len(plan['instances']),groups=rows,
        admitted=sum(len(r['admissions']) for r in rows),complete=True,
        execution_seconds=sum(r['execution_seconds'] for r in rows),model_calls=0)
    if read(out/'result.json')!=result:raise ValueError('Batch summary differs')
    return dict(schema='banked-crossdomain-batch-audit-v1',complete=True,admitted=result['admitted'],
        execution_seconds=result['execution_seconds'],cost={k:sum(r['cost'][k] for r in rows)
        for k in ('compile_count','simulation_count','compile_seconds','simulation_seconds')},model_calls=0,new_eda_calls=0)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['run','audit']);p.add_argument('planfile');p.add_argument('out');a=vars(p.parse_args());command=a.pop('command')
    print(json.dumps(globals()[command](**a),indent=2))
