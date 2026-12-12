"""Freeze complete trusted control sets for one bounded shared compilation."""
import argparse
import json
import tempfile
from pathlib import Path
from .bank import ROOT, SOURCES, check, sha
from task_families.apb_register_v2.generate import inputs


def prepare(packages, config, out, seed=37, max_seconds=1800):
    out=Path(out)
    if out.exists():raise ValueError('Existing plans are immutable')
    rows=[];count=0
    for path in packages:
        path=Path(path).resolve();_,meta=inputs(path)
        count+=len(meta['references'])+len(meta['negative_controls'])
        rows.append(dict(path=str(path),manifest_sha256=sha(path/'manifest.json')))
    p=dict(schema='register-control-bank-plan-v1',sources={n:sha(ROOT/n) for n in SOURCES},
        packages=rows,config_sha256=sha(config),order=['shared'],seed=seed,random_count=24,
        max_seconds=max_seconds,max_compiles=1,max_simulations=count+3,model_calls=0,
        commercial_concurrency=1,invalid_selection_checks=['missing','negative','past_end'],
        producer_sha256=sha(__file__),
        stop='Stop on unexpected outcome, source change or resource bound; preserve partial evidence; no replacement.',
        scope='Complete per-instance controls, not a task reward or runtime qualification.')
    with tempfile.TemporaryDirectory() as temp:
        f=Path(temp)/'plan.json';f.write_text(json.dumps(p));check(f,config)
    with out.open('x') as f:json.dump(p,f,indent=2);f.write('\n')
    return p


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('config');p.add_argument('out');p.add_argument('packages',nargs='+')
    p.add_argument('--seed',type=int,default=37);p.add_argument('--max-seconds',type=int,default=1800)
    r=prepare(**vars(p.parse_args()));print(json.dumps(dict(max_compiles=1,max_simulations=r['max_simulations'],model_calls=0)))
