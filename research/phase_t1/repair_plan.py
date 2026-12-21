"""H1 paired historical trace study."""
from pathlib import Path
import argparse
from research.phase_t0.audit import load
from .plan import Plan


def make(storage,assets,seed):
    d=storage/'data/history-v1'
    p=Plan(storage,assets,'H1 history vs reference and failure context control')
    for path in d.iterdir():
        p.pin(path)
    for name in ['repairs','probe','repair_plan']:
        p.pin(Path('research/phase_t1')/(name+'.py'))
    args=['--data',d,'--prefix',assets/'icarus','--valid',d/'valid.jsonl','--panel','dev']
    if seed==21:
        p.job('history-base','probe','15',args)
    for method in ['repair','reference','feedback','design']:
        name=f'h1-{method}-{seed}'
        train=d/(method+'.jsonl')
        n=len(list(load(train)))
        p.job(name,'fit','15',['--train',train,'--valid',d/'valid.jsonl','--seed',seed,
                              '--order-seed',21,'--epochs',4,'--interval',n])
        for at in ([n,2*n] if seed==21 else [2*n]):
            adapter=storage/'runs'/name/'model'/f'step-{at:04}'
            p.job(name+f'-s{at}','probe','15',[*args,'--adapter',adapter,'--training',train])
    return p


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('storage','assets'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    for seed in (21,22,23):
        make(a.storage,a.assets,seed).save(a.storage/'plans'/f'h1-{seed}.json')
