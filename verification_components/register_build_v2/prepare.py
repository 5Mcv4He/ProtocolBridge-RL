"""Freeze a bounded cost comparison without starting EDA or granting admission."""
import argparse,json,tempfile
from pathlib import Path
from .study import SOURCES,ROOT,sha,check
from task_families.apb_register_v2.generate import inputs


def prepare(packages,config,out,seed=37,max_seconds=3600):
    config=Path(config).resolve();out=Path(out)
    if out.exists():raise ValueError('Existing plan cannot be overwritten')
    rows=[];count=0
    for path in packages:
        path=Path(path).resolve();_,meta=inputs(path)
        count+=len(meta['references'])+len(meta['negative_controls'])
        rows.append(dict(path=str(path),manifest_sha256=sha(path/'manifest.json')))
    plan=dict(schema='register-matched-build-study-v2',sources={n:sha(ROOT/n) for n in SOURCES},
        packages=rows,config_sha256=sha(config),order=['shared','fresh'],seed=seed,random_count=24,
        model_calls=0,commercial_concurrency=1,max_seconds=max_seconds,max_compiles=count+1,max_simulations=2*count+3,
        invalid_selection_checks=['missing','negative','past_end'],producer_sha256=sha(__file__),
        scope='Complete canonical trusted controls and equal inputs; build-cost evidence only, not admission.',
        stop='Stop unexpected classification, changed source or environment, insufficient resources or process failure; retain partial evidence.')
    with tempfile.TemporaryDirectory() as temp:
        probe=Path(temp)/'plan.json';probe.write_text(json.dumps(plan));check(probe,config)
    with out.open('x') as f:json.dump(plan,f,indent=2);f.write('\n')
    return plan


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('config');p.add_argument('out');p.add_argument('packages',nargs='+')
    p.add_argument('--seed',type=int,default=37);p.add_argument('--max-seconds',type=int,default=3600)
    r=prepare(**vars(p.parse_args()))
    print(json.dumps(dict(max_compiles=r['max_compiles'],max_simulations=r['max_simulations'],model_calls=0,eda_calls=0)))
