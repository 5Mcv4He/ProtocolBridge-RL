"""Quality-review gate before the unchanged qualified native consumer."""
import argparse,getpass,json
from pathlib import Path
from environment.task_pool_v4 import query,active_holds,REVIEWS,ROOT
from environment.task_consumer_v1 import prepare as prior_prepare,execute as prior_execute
from environment.ahb_backend_v1 import read,sha
FILES=['environment/task_pool_v4.py','environment/task_consumer_v2.py','verification_components/quality-reviews-v1.json']


def prepare(index,task_id,input_plan,out,trial_id,model='deepseek-flash',max_output_tokens=4096):
    p=query(index)
    if task_id not in {r['task_id'] for r in p['tasks']}:raise ValueError('Task not currently runnable; inspect quality holds and admission')
    plan=prior_prepare(index,task_id,input_plan,out,trial_id,model,max_output_tokens)
    plan['quality_gate_sources']={n:sha(ROOT/n) for n in FILES}
    Path(out).write_text(json.dumps(plan,indent=2)+'\n')
    return plan


def execute(planfile,out,password=None):
    p=read(planfile)
    if p.get('quality_gate_sources')!={n:sha(ROOT/n) for n in FILES}:raise ValueError('Quality gate or review registry changed')
    if active_holds(p['domain']):raise ValueError('Domain suspended by independent quality review')
    return prior_execute(planfile,out,password)


if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='command',required=True);a=s.add_parser('prepare')
    for n in ('index','task_id','input_plan','out','trial_id'):a.add_argument(n)
    a.add_argument('--model',default='deepseek-flash');a.add_argument('--max-output-tokens',type=int,default=4096)
    a=s.add_parser('run');a.add_argument('plan');a.add_argument('out');a.add_argument('--ask-sudo-password',action='store_true')
    a=vars(p.parse_args());c=a.pop('command')
    if c=='prepare':
        r=prepare(**a);print(json.dumps(dict(task_id=r['trials'][0]['task_id'],mode=r['mode'])))
    else:
        password=getpass.getpass('Temporary runtime password: ') if a.pop('ask_sudo_password') else None
        print(json.dumps(execute(a['plan'],a['out'],password),indent=2))
