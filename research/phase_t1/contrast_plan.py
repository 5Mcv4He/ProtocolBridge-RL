"""Seed-paired development comparisons. Costly midpoints retained, reported by arm."""
import argparse
from pathlib import Path
from .plan import Plan


def program(storage,assets):
    paths=storage/'data/strategies-v1'
    plan=Plan(storage,assets,'C1 paired expression, coverage, curriculum, format and model controls')
    plan.pin(paths/'manifest.json')
    for seed in [21,22,23]:
        for arm in ['canonical','mixed','fixed-a','fixed-b','low24','mid48','low24multi',
                    'easyfirst','hardfirst','dedup','format']:
            if seed==21 and arm=='canonical':
                continue
            plan.train(f'{arm}-15-{seed}','15',paths/(arm+'.jsonl'),96,seed=seed,
                       order='fixed' if arm in ('easyfirst','hardfirst') else 'shuffle',
                       middle=seed==21 or arm=='canonical')
    for arm in ['easyonly','hardonly']:
        plan.train(f'{arm}-15-21','15',paths/(arm+'.jsonl'),96)
    for seed in (22,23):
        plan.train(f'order-{seed}','15',paths/'canonical.jsonl',96,order_seed=seed,middle=False)
    for size in ('05','3'):
        for arm in ['low24','mixed']:
            plan.train(f'{arm}-{size}-21',size,paths/(arm+'.jsonl'),96)
    return plan


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('storage','assets','plan'):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    program(a.storage,a.assets).save(a.plan)
