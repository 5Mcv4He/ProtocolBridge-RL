"""Freeze an SDK mechanism probe for a qualified routed bridge. No model calls."""
import argparse
import json
import secrets
from pathlib import Path

from environment.ahb_router_admission_v1 import DOMAIN, validate, write_new
from environment.ahb_router_backend_v1 import ROOT, derive, read, sha
from environment.native_tools import run_material_v6 as runner


def inputs(package, out):
    seeds = dict(zip(('public','terminal','heldout'), secrets.SystemRandom().sample(range(2**31), 3)))
    paths = {}
    for role,value in derive(read(package/'contract.json'), seeds).items():
        path = Path(out).resolve()/(role+'.json')
        write_new(path,value)
        paths[role] = str(path)
    return dict(inputs=paths, seeds=seeds)


def prepare(admission, config, out):
    admission,config,out = (Path(p).resolve() for p in (admission,config,out))
    a = validate(admission,config)
    p = Path(a['package'])
    out.mkdir(parents=True,exist_ok=False)
    iv = inputs(p,out)
    content = (p/'controls/reference_direct.sv').read_text()
    regrouped = content.replace('clk,rst_n,hsel','clk,input wire rst_n,hsel',1)
    if regrouped == content:
        raise ValueError('Expected equivalent grouping challenge')
    actions = [('read',dict(file='spec.md')),('read',dict(file='bridge.sv')),
               ('edit',dict(file='bridge.sv',content=regrouped)),('test',{}),('submit',{}),
               ('edit',dict(file='bridge.sv',content='must not run'))]
    calls = [dict(type='tool-call',id='routed-%d'%i,name=k,arguments=json.dumps(v))
             for i,(k,v) in enumerate(actions)]
    row = dict(trial_id='mechanism',task_id=a['task_id'],admission=str(admission),
               admission_sha256=sha(admission),mechanism_calls=calls,
               input_sha256={k:sha(v) for k,v in iv['inputs'].items()},**iv)
    plan = dict(schema='native-engineering-material-study-v6',mode='mechanism',domain=DOMAIN,
                runner=runner.__name__,model='no-model-mechanism',reasoning_effort='off',
                max_trials=1,max_actions=20,max_requests=20,max_tests=2,max_output_tokens=4096,
                max_solver_seconds=3600,max_terminal_grader_seconds=2400,max_heldout_grader_seconds=2400,
                config=str(config),config_sha256=sha(config),prompts={'bridge.sv':runner.prompt('bridge.sv')},
                source_files={n:sha(ROOT/n) for n in sorted(runner.required_sources(DOMAIN))},trials=[row],
                limits=dict(models=0,compiles=3,simulations=3*(2+3*len(read(p/'contract.json')['windows'])),
                            concurrency=1,stop='No replacement after error or interruption'))
    write_new(out/'plan.json',plan)
    return sha(out/'plan.json')


if __name__ == '__main__':
    ap=argparse.ArgumentParser()
    for key in ('admission','config','out'):
        ap.add_argument(key)
    print(prepare(**vars(ap.parse_args())))
