"""Reproduce the bounded reset-observation challenge in a trusted EDA workspace.

This is a quality probe, not a new task verifier or a candidate grading API.
Historical modules stay untouched. It requires licensed VCS/APB VIP and a
complete generated register package. Configuration and all logs stay local.
"""
import argparse,json,os,subprocess,sys,time
from pathlib import Path
from environment.ahb_backend_v1 import sha
ROOT=Path(__file__).resolve().parents[1]
NAMES=('campaign.py','contract.py','generate.py','verification.py','results.py','tb.sv.in')


def prepare(package,out):
    package,out=Path(package),Path(out);out.mkdir(parents=True,exist_ok=False)
    reference=(package/'fixtures/reference.sv').read_text();c=json.loads((package/'contract.json').read_text())
    # This historical quality finding is reproduced on the exact reviewed
    # mixed contract. It is not generalized to arbitrary generated packages.
    review=json.loads((ROOT/'experiments/task-space-v2/register-reset-edge-v1/review.json').read_text())
    if c!=review['contract']:raise ValueError('Use the reviewed mixed contract')
    anchor='pready=rst_n && psel && penable && (waits>=2);'
    if reference.count(anchor)!=1:raise ValueError('Reference structure differs')
    registered=reference.replace(anchor,'pready=(waits>=2);')
    checker=(ROOT/'task_families/apb_register_v1/tb.sv.in').read_text()
    point='   if(pready!==0) `uvm_error("PB_TIMING","PREADY not low in reset")'
    if checker.count(point)!=1:raise ValueError('Checker structure differs')
    post=checker.replace(point,'   #1; // Independent probe: observe synchronous-reset state after NBA.\n'+point)
    rows=[]
    for name,source,tb,reward in [('reference_legacy',reference,checker,1),('registered_legacy',registered,checker,0),
            ('registered_post_nba',registered,post,1),('always_ready_post_nba',registered.replace('pready=(waits>=2);',"pready=1'b1;"),post,0)]:
        d=out/name;mod=d/'task_families/apb_register_v1';mod.mkdir(parents=True)
        for n in NAMES:(mod/n).write_bytes((ROOT/'task_families/apb_register_v1'/n).read_bytes())
        (mod/'tb.sv.in').write_text(tb);(d/'candidate.sv').write_text(source);(d/'contract.json').write_text(json.dumps(c))
        rows.append(dict(name=name,expected_reward=reward,files={str(p.relative_to(d)):sha(p) for p in d.rglob('*') if p.is_file()}))
    plan=dict(schema='register-reset-observation-probe-v1',max_grades=4,max_total_seconds=1200,model_calls=0,rows=rows)
    (out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n');return plan


def run(package,config,out):
    out=Path(out).resolve();plan=prepare(package,out);start=time.monotonic();rows=[]
    for row in plan['rows']:
        if time.monotonic()-start>1000:raise TimeoutError('Probe batch budget')
        d=out/row['name']
        if any(sha(d/n)!=h for n,h in row['files'].items()):raise ValueError('Probe source changed')
        args=[sys.executable,'-m','task_families.apb_register_v1.campaign','contract.json','candidate.sv','grade',str(Path(config).resolve()),'--seed','120212','--random-count','24']
        env=dict(os.environ,PYTHONPATH=str(d))
        with (d/'process.log').open('wb') as f:r=subprocess.run(args,cwd=d,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=800)
        value=json.loads((d/'grade/result.json').read_text());rows.append(dict(name=row['name'],result=value,exit_code=r.returncode))
        (out/'results.json').write_text(json.dumps(rows,indent=2)+'\n')
        if r.returncode or value['reward']!=row['expected_reward']:raise RuntimeError('Unexpected probe outcome; retain evidence')
    return dict(complete=True,controls=4,not_task_readmission=True,model_calls=0)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('package');p.add_argument('config');p.add_argument('out');a=p.parse_args();print(json.dumps(run(a.package,a.config,a.out)))
