"""Bounded cross-domain production using existing qualified semantic producers.

This entry creates and statically rechecks materials. It does not grant
industrial admission, consume model APIs, or treat parameter instances as new
engineering capabilities. Completed receipts are verified rather than replaced.
"""
import argparse,hashlib,json,re,shutil,time,tempfile
from pathlib import Path
from task_families.production_lock import exclusive
from task_families.apb_register_v2 import generate as register
from task_families.ahb_to_apb_v1 import generate as ahb
ROOT=Path(__file__).resolve().parents[1]
DOMAINS=('apb_register_v2','ahb_to_apb_v1')
SOURCES=sorted(set(register.DEPENDENCIES+tuple('task_families/ahb_to_apb_v1/'+n for n in ahb.PRODUCER_FILES)+(
    'task_families/material_batch_v1.py','task_families/production_lock.py')))


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def save(p,v):
    p=Path(p);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(v,indent=2)+'\n');tmp.replace(p)


def semantic_key(domain,c):
    if domain not in DOMAINS:raise ValueError('Unknown bounded production domain')
    contract={k:v for k,v in c.items() if k!='task_id'}
    if domain=='apb_register_v2':contract=dict(contract,registers=sorted(contract['registers'],key=lambda r:r['address']))
    semantic_domain={'apb_register_v2':'apb-register-contract-v1','ahb_to_apb_v1':'finite-ahb-apb-contract-v1'}[domain]
    content=dict(domain=semantic_domain,contract=contract)
    return hashlib.sha256(json.dumps(content,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def producer(domain):
    if domain=='apb_register_v2':return register
    if domain=='ahb_to_apb_v1':return ahb
    raise ValueError('Unknown bounded production domain')


def material_check(domain,c,package):
    package=Path(package)
    if any(p.is_symlink() for p in package.rglob('*')):raise ValueError('Symlinked material forbidden')
    with tempfile.TemporaryDirectory() as tmp:
        expected=Path(tmp)/'expected';producer(domain).generate(c,expected)
        files={str(p.relative_to(expected)):sha(p) for p in expected.rglob('*') if p.is_file()}
    actual={str(p.relative_to(package)):sha(p) for p in package.rglob('*') if p.is_file()}
    if files!=actual:raise ValueError('Complete canonical material set differs')
    return sha(package/'manifest.json')


def validate(plan):
    required={'schema','sources','contracts','excluded_semantics','limits'}
    if not isinstance(plan,dict) or set(plan)!=required or plan['schema']!='cross-domain-material-production-v1':raise ValueError('Exact frozen production plan required')
    if plan['sources']!={n:sha(ROOT/n) for n in SOURCES}:raise ValueError('Production sources differ or incomplete')
    limits=plan['limits']
    if (not isinstance(limits,dict) or set(limits)!={'max_candidates','minimum_free_bytes'}
            or type(limits['max_candidates'])!=int or not 1<=len(plan['contracts'])<=limits['max_candidates']<=40
            or type(limits['minimum_free_bytes'])!=int or limits['minimum_free_bytes']<1024**3):raise ValueError('Bounded candidate and storage limits required')
    if not isinstance(plan['excluded_semantics'],list) or any(not isinstance(h,str) or re.fullmatch('[0-9a-f]{64}',h) is None for h in plan['excluded_semantics']):raise ValueError('Explicit semantic exclusion inventory required')
    ids=set();keys=set(plan['excluded_semantics'])
    for row in plan['contracts']:
        if set(row)!={'domain','contract','engineering_change'} or not isinstance(row['engineering_change'],str) or not row['engineering_change'].strip():raise ValueError('Engineering difference required')
        domain=row['domain'];c=row['contract'];producer(domain).validate(c)
        key=semantic_key(domain,c)
        if c['task_id'] in ids or key in keys:raise ValueError('Duplicate identity or existing semantic contract')
        ids.add(c['task_id']);keys.add(key)
    return plan


def run(planfile,out):
    planfile,out=Path(planfile).resolve(),Path(out).resolve();plan=validate(read(planfile))
    with exclusive(out):
        freeze=out/'plan.json'
        if freeze.exists():
            if sha(freeze)!=sha(planfile):raise ValueError('Cannot resume with changed production plan')
        else:freeze.write_bytes(planfile.read_bytes())
        rows=[]
        for index,item in enumerate(plan['contracts']):
            validate(plan);domain=item['domain'];c=item['contract'];dest=out/c['task_id'];receipt=out/(c['task_id']+'.json')
            if receipt.exists():
                r=read(receipt)
                if r['plan_sha256']!=sha(planfile) or r['task_id']!=c['task_id'] or r['domain']!=domain or r.get('admitted') is not False or r.get('model_trials')!=0 or r.get('semantic_key')!=semantic_key(domain,c):raise ValueError('Changed production receipt')
                if r['status']=='generated_static_checked' and material_check(domain,c,dest)!=r['manifest_sha256']:raise ValueError('Completed generated material changed')
                rows.append(r)
                if r['status']!='generated_static_checked':break
                continue
            if dest.exists():raise ValueError('Interrupted candidate retained; no automatic replacement')
            if shutil.disk_usage(out).free<plan['limits']['minimum_free_bytes']:
                save(out/'resource-stop.json',dict(before_task=c['task_id'],reason='storage_reserve'));break
            start=time.monotonic();r=dict(task_id=c['task_id'],domain=domain,plan_sha256=sha(planfile),semantic_key=semantic_key(domain,c),engineering_change=item['engineering_change'],admitted=False,model_trials=0)
            try:
                producer(domain).generate(c,dest)
                r.update(status='generated_static_checked',manifest_sha256=material_check(domain,c,dest),bytes=sum(p.stat().st_size for p in dest.rglob('*') if p.is_file()),files=sum(p.is_file() for p in dest.rglob('*')))
            except Exception as e:r.update(status='generation_or_static_rejection',error_type=type(e).__name__)
            r['wall_seconds']=time.monotonic()-start;save(receipt,r);rows.append(r)
            print(json.dumps(dict(task_id=c['task_id'],status=r['status'])),flush=True)
            if r['status']!='generated_static_checked':break
        result=dict(schema='cross-domain-material-results-v1',requested=len(plan['contracts']),records=rows,
                    static_checked=sum(r['status']=='generated_static_checked' for r in rows),
                    complete=len(rows)==len(plan['contracts']),industrial_admitted=0,model_trials=0,
                    scope='Material production and complete static regeneration only; not industrial qualification')
        save(out/'result.json',result);return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('plan');p.add_argument('out');a=p.parse_args();print(json.dumps(run(a.plan,a.out),indent=2))
