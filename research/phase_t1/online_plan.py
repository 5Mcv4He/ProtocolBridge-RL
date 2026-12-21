"""Warm start a matched continuation and on-policy trials. No filtering or retries."""
import argparse
from pathlib import Path
from .plan import Plan


def program(storage,assets,method):
    p=Plan(storage,assets,'O1 seed 47 single exposure, fixed groups of four: '+method)
    adapter=storage/'runs/canonical-15-21/model/step-0096'
    for item in ('adapters.safetensors','state.json','adapter_config.json'):
        p.pin(adapter/item)
    p.pin(Path('research/phase_t1/online.py'))
    p.pin(Path('task_families/lin_service/logic.py'))
    train=p.data/'train.jsonl'
    args=['--train',train,'--valid',p.data/'valid.jsonl','--lr',1e-5,'--seed',47]
    name='o1-'+method
    path=storage/'runs'/name/'model'
    if method=='continue':
        p.job(name,'fit','15',[*args,'--warm',adapter,'--epochs',1,'--order-seed',47,'--interval',24])
        for n in [24,48,72,96]:
            p.score(name+f'-s{n}','15',path/f'step-{n:04}',train)
    else:
        smoke=method=='smoke'
        p.job(name,'online','15',[*args,'--adapter',adapter,'--prefix',assets/'icarus',
                     '--method','dense' if smoke else method,'--groups',4 if smoke else 192])
        for n in ([] if smoke else [192] if method=='observe' else [48,96,144,192]):
            p.score(name+f'-g{n}','15',path/f'group-{n:04}',train)
    return p


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('storage','assets'):
        p.add_argument(name,type=Path)
    p.add_argument('method',choices=['smoke','continue','observe','strict','dense','mean'])
    p.add_argument('plan',type=Path)
    a=p.parse_args()
    program(a.storage,a.assets,a.method).save(a.plan)
