"""Build a fresh replay; development feedback must precede any confirmatory opening."""
from pathlib import Path
from .queue import plan,fit
from .evaluate import job

def initial(root):
    return [fit(root,'pilot05','paired',size='05',epochs=1),fit(root,'pair21','paired')]

def sft(root):
    early=[job('pilot05','05'),job('pair21'),job('base'),job('t1-canonical-21'),job('t1-neutral-21')]
    for seed in (21,22,23):
        for arm in ('paired','mixed','common','local','hybrid','diverse','half','repeat','paraphrase'):
            if arm=='paired' and seed==21:continue
            name=('pair' if arm=='paired' else arm)+str(seed)
            early.extend([fit(root,name,arm,seed),job(name)])
        if seed!=21:early.extend([job('t1-canonical-'+str(seed)),job('t1-neutral-'+str(seed))])
    return early

if __name__=='__main__':
    import sys
    p=Path(sys.argv[1])
    for name,jobs in [('first',initial(p)),('sft',sft(p))]:
        if not (p/'plans'/(name+'.json')).exists():plan(p,name,jobs)
