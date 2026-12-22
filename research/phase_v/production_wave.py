"""Fixed paired runs on shortest production tests and readback diagnosis."""
from collections import defaultdict

from research.phase_iv6.coverage import require
from . import production_entry, semantics


def index():
    return {item['config']:(bank,item,slot,p)
            for bank in (production_entry.PROGRAM,production_entry.RETEST)
            for item,slot,p in bank.catalog()}


def schedule(entries):
    groups = defaultdict(list)
    for bank,item,slot,p in entries.values():
        key = (semantics.key(p.family,p.prefix,p.observed) if bank.stem=='retest'
               else semantics.key(p.family,p.name))
        groups[key].append((bank,item,slot,p))
    require(len(groups)==35,'Changed test population')
    for wave in range(1,4):
        for n,key in enumerate(sorted(groups,key=lambda k:semantics.key('production',wave,k))):
            bundle = groups[key]
            bench = bundle[0][0].stem
            if bench=='retest':
                require({p.restart for *_,p in bundle}=={True,False}, 'Unpaired restart')
            else:
                require({s['origin'] for _,_,s,_ in bundle}=={'blank','diagnose'},'Unpaired program')
            require(len(bundle)==2 and len({s['verifier'] for _,_,s,_ in bundle})==1,'Changed pair')
            for i,(bank,item,slot,p) in enumerate(sorted(bundle,key=lambda r:
                    semantics.key('test-order',wave,r[1]['config']))):
                arm = ('cold' if p.restart else 'warm') if bench=='retest' else slot['origin']
                yield dict(wave=wave,trial=f'prod-v1-w{wave}-{2*n+i:02d}',stem=bank.stem,
                           pair=key,panel='production',config=item['config'],parent=p.name,arm=arm,
                           family=item['family'],role=item['activity'],slot=slot)


def blocks(entries):
    jobs = list(schedule(entries))
    offsets = [0,*range(2,210,10)]
    for i,j in zip(offsets,offsets[1:]+[210],strict=True):
        yield 'history-'+jobs[i]['trial'],jobs[i:j]
