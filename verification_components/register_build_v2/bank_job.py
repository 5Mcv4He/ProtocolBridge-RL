"""Launch once or recover the same bounded bank job through the trusted transport."""
import argparse
import json
from pathlib import Path
from environment.frozen_eda_job_v1 import Transport, save, sha
from environment.register_banked_admission_v1 import execution
from .bank import ROOT, SOURCES
from .bank_plan import prepare


def launch(packages,config,out):
    out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False)
    transport=Transport(config)
    save(out/'config.json',{k:transport.cfg[k] for k in ('eda_env_script','apb_vip_root')})
    p=prepare(packages,out/'config.json',out/'local-plan.json')
    files={n:(ROOT/n).read_bytes() for n in SOURCES+['environment/durable_job.py']}
    for i,row in enumerate(p['packages']):
        package=Path(row['path']);prefix='materials-%02d'%i;row['path']=prefix
        files.update({prefix+'/'+str(f.relative_to(package)):f.read_bytes()
                      for f in package.rglob('*') if f.is_file()})
    save(out/'plan.json',p)
    files.update({n:(out/n).read_bytes() for n in ('plan.json','config.json')})
    identity=dict(role='register-control-bank-v1',plan_sha256=sha(out/'plan.json'),model_calls=0)
    transport.launch(files,'verification_components.register_build_v2.bank',
                     ['run','plan.json','config.json','study'],out,identity)
    return recover(config,out)


def recover(config,out):
    """No replacement job, rescore, or compilation is permitted in this path."""
    out=Path(out).resolve();transport=Transport(config)
    d=json.loads((out/'deployment.json').read_text());p=json.loads((out/'plan.json').read_text())
    if (d['request']['identity'].get('plan_sha256')!=sha(out/'plan.json')
            or d['request']['module']!='verification_components.register_build_v2.bank'):
        raise ValueError('Recovery identity differs')
    _,job,_=transport.collect(out,['study','plan.json','config.json']+[x['path'] for x in p['packages']],
                              d['request']['identity'],max_wait=1900)
    if job['exit_code']!=0:raise ValueError('Incomplete bank job retained; no automatic restart')
    result=execution(out,config)
    target=out/'audit.json'
    if target.exists():
        if json.loads(target.read_text())!=result:raise ValueError('Completed audit differs')
    else:
        with target.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='command',required=True)
    for name in ('launch','recover'):
        q=s.add_parser(name);q.add_argument('config');q.add_argument('out')
        if name=='launch':q.add_argument('packages',nargs='+')
    a=vars(p.parse_args());command=a.pop('command');r=globals()[command](**a)
    print(json.dumps({k:v for k,v in r.items() if k!='rows'},indent=2))
