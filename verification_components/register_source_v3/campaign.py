"""Trusted source-gate wrapper; compile exactly the submitted bytes.

Only this reviewed wrapper bypasses the v2 lexical gate after the new semantic
and unchanged safety checks. No caller-selectable trusted-controls or variant
argument is exposed. Functional stimulus, checks and classification are v2.
"""
import argparse,json,time
from pathlib import Path
from task_families.apb_register_v2.campaign import grade as functional_grade,sha,save
from task_families.apb_register_v1.contract import validate
from .policy import source_policy


def grade(contract,source,out,config,seed=0,random_count=24):
    validate(contract);source=Path(source);out=Path(out);started=time.monotonic()
    raw=source.read_bytes()
    try:reason=source_policy(raw.decode('utf-8'))
    except UnicodeDecodeError:reason='invalid_encoding'
    if reason:
        out.mkdir(parents=True,exist_ok=False)
        result=dict(task_id=contract['task_id'],reward=None,category='invalid_submission',verification_complete=False,
            reason=reason,source_sha256=sha(source),wall_seconds=time.monotonic()-started)
    else:
        result=functional_grade(contract,source,out,config,seed,random_count,trusted_controls=True,variant=0)
    if source.read_bytes()!=raw:raise ValueError('Candidate changed during execution')
    result.update(source_policy_version='register-source-policy-v3',source_policy_sha256=sha(Path(__file__).with_name('policy.py')),
        interface_parser_sha256=sha(Path(__file__).parents[1]/'rtl_interface_v1/ports.py'),source_gate_wrapper_sha256=sha(__file__))
    save(out/'result.json',result);return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('contract');p.add_argument('source');p.add_argument('out');p.add_argument('config')
    p.add_argument('--seed',type=int,default=0);p.add_argument('--random-count',type=int,default=24);a=p.parse_args()
    print(json.dumps(grade(json.loads(Path(a.contract).read_text()),a.source,a.out,a.config,a.seed,a.random_count),indent=2))
