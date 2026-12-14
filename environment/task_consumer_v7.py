"""Prepare and execute a frozen model episode selected from the actual task pool.

No Task-ID-specific runner or source rewrite. This initial interface consumes
explicitly qualified material domains; historical pool entries keep their own
explicit runners. It does not schedule an unbounded model batch.
"""
import argparse
import getpass
import json
from pathlib import Path
from environment.task_pool_v9 import query
from environment.task_pool_v4 import active_holds
from importlib import import_module
from environment.ahb_backend_v1 import read,sha,ROOT

PRODUCER_FILES=['environment/task_consumer_v7.py','environment/task_pool_v9.py','environment/task_pool_v8.py','environment/task_pool_v7.py','environment/task_pool_v6.py','environment/task_pool_v5.py','environment/task_pool_v4.py',
                'environment/task_pool_v3.py','verification_components/quality-reviews-v1.json']


def profile(runner):
    versions={'environment.native_tools.run_material_v1':1,'environment.native_tools.run_material_v2':2,'environment.native_tools.run_material_v3':3,'environment.native_tools.run_material_v4':4,'environment.native_tools.run_material_v5':5,'environment.native_tools.run_material_v6':6}
    if runner not in versions:raise ValueError('Use the explicitly listed historical runner for this entry')
    v=versions[runner]
    return (import_module('environment.material_domains_v%d'%v),
            import_module('environment.material_consumer_qualification_v%d'%v),import_module(runner),v)


def prepare(index,task_id,input_plan,out,trial_id,model='deepseek-flash',max_output_tokens=4096):
    if type(max_output_tokens)!=int or not 1<=max_output_tokens<=8192:raise ValueError('Bounded output required')
    pool=query(index);matches=[r for r in pool['tasks'] if r['task_id']==task_id]
    if len(matches)!=1:raise ValueError('One actually runnable task required')
    selected=matches[0]
    domains,consumer,native,version=profile(selected['runner'])
    if not isinstance(trial_id,str) or not trial_id or not trial_id.replace('-','').replace('_','').isalnum():raise ValueError('Stable episode identity required')
    domain=selected['domain'];a=domains.load(domain).validate(selected['admission'],selected['config']);iv=read(input_plan)
    backend=domains.load(domain).Backend(a['package'],a['package_manifest_sha256'],selected['config'],iv['inputs'],iv['seeds'])
    row=dict(trial_id=trial_id,task_id=task_id,admission=selected['admission'],admission_sha256=selected['admission_sha256'],
             inputs=iv['inputs'],seeds=iv['seeds'],input_sha256=backend.input_sha256)
    plan=dict(schema='native-engineering-material-study-v%d'%version,runner=selected['runner'],mode='model',domain=domain,model=model,
        reasoning_effort='off',sampling_seed_available=False,exact_weight_revision_available=False,
        max_trials=1,max_actions=20,max_requests=20,max_tests=2,max_output_tokens=max_output_tokens,
        max_solver_seconds=3600,max_terminal_grader_seconds=2400,max_heldout_grader_seconds=2400,
        config=selected['config'],config_sha256=selected['config_sha256'],
        consumer_qualification=selected['consumer_qualification'],consumer_qualification_sha256=selected['consumer_qualification_sha256'],
        pool_sha256=sha(index),selection=selected,producer_sources={n:sha(ROOT/n) for n in PRODUCER_FILES},
        prompts={'bridge.sv':native.prompt('bridge.sv')},source_files={n:sha(ROOT/n) for n in sorted(native.required_sources(domain))},trials=[row])
    with Path(out).open('x') as f:json.dump(plan,f,indent=2);f.write('\n')
    return plan


def execute(planfile,out,password=None):
    plan=read(planfile)
    if plan.get('mode')!='model' or len(plan['trials'])!=1:raise ValueError('One explicitly frozen model episode required')
    if plan.get('producer_sources')!={n:sha(ROOT/n) for n in PRODUCER_FILES}:raise ValueError('Consumer producer changed')
    if sha(plan['consumer_qualification'])!=plan['consumer_qualification_sha256']:raise ValueError('Consumer qualification changed')
    if active_holds(plan['domain']) or (plan['domain'] in ('ahb_to_apb_banked_v1','ahb_router_v1') and active_holds('ahb_to_apb_v1')):raise ValueError('Domain suspended by independent quality review')
    domains,consumer,native,version=profile(plan['runner'])
    if plan['schema']!='native-engineering-material-study-v%d'%version:raise ValueError('Wrong runner version')
    consumer.validate(plan['consumer_qualification'],plan['config'],plan['domain'])
    return native.execute(planfile,plan['trials'][0]['trial_id'],out,password)


if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    q=sub.add_parser('prepare')
    for name in ('index','task_id','input_plan','out','trial_id'):q.add_argument(name)
    q.add_argument('--model',default='deepseek-flash');q.add_argument('--max-output-tokens',type=int,default=4096)
    r=sub.add_parser('run');r.add_argument('plan');r.add_argument('out');r.add_argument('--ask-sudo-password',action='store_true')
    args=vars(p.parse_args());command=args.pop('command')
    if command=='prepare':
        result=prepare(**args);print(json.dumps(dict(task_id=result['trials'][0]['task_id'],domain=result['domain'],mode=result['mode'])))
    else:
        password=getpass.getpass('Temporary runtime password: ') if args['ask_sudo_password'] else None
        result=execute(args['plan'],args['out'],password);print(json.dumps(result,indent=2))
