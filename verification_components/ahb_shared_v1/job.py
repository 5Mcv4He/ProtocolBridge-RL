"""Launch once, or recover the same durable production job without rerunning it."""
import argparse,json
from pathlib import Path
from environment.frozen_eda_job_v1 import Transport,save,sha
from environment.ahb_banked_admission_v1 import method_check,runtime_check,execution
from .production import items,SOURCES,ROOT


def recover(config,out):
    out=Path(out).resolve();t=Transport(config);d=json.loads((out/'deployment.json').read_text());identity=d['request']['identity']
    if (d['request']['module']!='verification_components.ahb_shared_v1.production'
            or d['request']['args']!=['plan.json','config.json','study'] or identity.get('models')!=0):
        raise ValueError('Not an existing bounded production job')
    p=json.loads((out/'plan.json').read_text())
    if identity.get('plan_sha256')!=sha(out/'plan.json'):raise ValueError('Recovery plan differs')
    names=['study']+[x['package'] for x in p['instances']]+[x['input'] for x in p['instances']]+['config.json','plan.json']
    e,state,h=t.collect(out,names,identity,max_wait=60)
    if state.get('exit_code')!=0:raise RuntimeError('Original production job failed; preserve its evidence')
    selected,report=execution(out,config)
    return dict(schema='ahb-shared-production-recovery-v1',instances=len(selected),audit=report,evidence_sha256=h,admitted=False)


def launch(planfile,config,method,runtime,out):
    planfile=Path(planfile).resolve();p=json.loads(planfile.read_text());selected=items(p,planfile.parent)
    method_check(method,config);runtime_check(runtime,config)
    t=Transport(config);out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False)
    files={n:(ROOT/n).read_bytes() for n in SOURCES+['environment/durable_job.py']}
    for row,x in zip(p['instances'],selected):
        files[row['input']]=(planfile.parent/row['input']).read_bytes()
        files.update({str(Path(row['package'])/f.relative_to(x['package'])):f.read_bytes() for f in x['package'].rglob('*') if f.is_file() and '__pycache__' not in f.parts})
    files['plan.json']=planfile.read_bytes();files['config.json']=(json.dumps({k:t.cfg[k] for k in ('eda_env_script','ahb','apb')},indent=2)+'\n').encode()
    (out/'plan.json').write_bytes(files['plan.json'])
    save(out/'launch.json',dict(launcher_sha256=sha(__file__),method_sha256=sha(method),runtime_sha256=sha(runtime),plan_sha256=sha(planfile),model_calls=0))
    identity=dict(role='ahb_cross_instance_production',plan_sha256=sha(planfile),models=0)
    t.launch(files,'verification_components.ahb_shared_v1.production',['plan.json','config.json','study'],out,identity)
    return dict(launched=True,admitted=False,recovery='Use recover with the same directory; an observation timeout is not permission to restart.')


if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='command',required=True)
    for name,fields in [('launch',['planfile','config','method','runtime','out']),('recover',['config','out'])]:
        q=s.add_parser(name)
        for f in fields:q.add_argument(f)
    a=vars(p.parse_args());result=globals()[a.pop('command')](**a)
    print(json.dumps({k:v for k,v in result.items() if k!='audit'},indent=2))
