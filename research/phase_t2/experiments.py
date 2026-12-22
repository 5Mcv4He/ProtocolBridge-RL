"""Successors of the paired repair baseline. Declare before running these arms."""
from pathlib import Path
import sys
from .queue import plan,sha,read
from .evaluate import job,adapter

def lab(root,source,phase='dev',**kw):
    return dict(name='lab-'+phase+'-'+source,source=source,module='agent',size='15',
                deps=[source],data=sha(root/f'lab-{phase}.jsonl'),panel=phase,seed=21,lr=5e-5,**kw)

def methods(root):
    for seed in [21,22,23]:
        source=f'pair{seed}'
        for method in ['chosen','dpo','reverse','strict','dense','clip']:
            if method in ['reverse','clip'] and seed!=21:continue
            name=f'{method}{seed}'
            online=method in ('strict','dense','clip')
            yield dict(name=name,module='learn',size='15',source=source,deps=[source],seed=seed,
                       method='strict' if method=='clip' else method,lr=1e-5,beta=.1,
                       count=96 if online else 192,clip=1. if method=='clip' else 4.,
                       receipt=sha(root/'preferences/receipt.json'))
            yield job(name)

def agents(root):
    for seed in [21,22,23]:
        source=f'pair{seed}'
        yield lab(root,source)
        for method in ['terminal','silent','test','evidence','teacher','dpo']:
            name=f'lab-{method}{seed}'
            x=lab(root,source,'train')
            x.update(name=name,method=method,seed=seed,count=32)
            yield x
            yield lab(root,name)

def trials(root):
    for method in ('dpo','strict'):
        yield dict(name='smoke-'+method,module='learn',size='05',source='pilot05',deps=['pilot05'],
                seed=21,method=method,lr=1e-5,beta=.1,count=4,clip=4.,receipt=sha(root/'preferences/receipt.json'))
    for method in ('terminal','dpo'):
        x=lab(root,'pilot05','train')
        x.update(name='smoke-lab-'+method,method=method,count=4,size='05')
        yield x
    x=lab(root,'smoke-lab-terminal')
    x.update(size='05')
    yield x

if __name__=='__main__':
    root=Path(sys.argv[1])
    for key,fn in [('trials',trials),('methods',methods),('agents',agents)]:
        plan(root,key,list(fn(root)))
