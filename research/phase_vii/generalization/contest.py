"""A narrow instrument for blind comparison of *actual* independent model completions."""
import gzip
import json
import sys
from collections import Counter,defaultdict
from pathlib import Path
from . import paired,replication
from .probes import observe
from .systems import targets,TARGETS,statement
from .holdout import REPORT
from ..archive import save
from research.phase_vi.assets import pin,require
from research.phase_vi.pipeline import write


def pool(series):
    # Drop outcomes before constructing diagnostic episodes.
    with gzip.open(REPORT/(series+'.ndjson.gz')) as stream:
        return {r['run']:r['result']['rows'] for r in map(json.loads,stream)}


def profile(c,src,vectors):
    try:
        values,_=observe(c,src,vectors)
    except ValueError as exc:
        if str(exc)!='Compilation error':
            raise
        return dict(status='compile')
    if any(set(x)-{'0','1'} for x in values):
        return dict(status='unknown')
    return dict(status='measured',values=values)


def alternative(version,a,b,golden):
    for t,(x,y) in enumerate(zip(a,b,strict=True)):
        for j,(v,w) in enumerate(zip(x,y,strict=True)):
            if (v!=w)==version:
                return dict(edge=t,bit=len(x)-1-j,read=[int(v),int(w)],sample=int(golden[t][j]))
    return None


def compare(series,outputs):
    is_old=series=='twin'
    sites=TARGETS if is_old else replication.SITES
    generator=targets if is_old else replication.systems
    tasks=paired.pairs() if is_old else replication.build()
    engine={c.family:(c,g,c.source(l[0])) for group,c,g,l in generator()}
    cache={}
    panel=[]
    for obj,(c,g,ref) in engine.items():
        vectors=g.steps.material(c,'public')[1].splitlines()
        width=sum(w for w,k in c.outputs)
        golden=[row[-width:] for row in vectors]
        ports=[s[0] for s in sites[obj]]
        def drive(text):
            parsed=paired.extract(text,ports,ref)
            if not parsed:
                return dict(status='format')
            src=ref
            for dst,patch in zip(ports,parsed,strict=True):
                src=src.replace(statement(src,dst),patch)
            sha=pin(src)
            if sha not in cache:
                cache[sha]=dict(source=sha,**profile(c,src,vectors))
            return cache[sha]
        for idx,t in enumerate(tasks['test']):
            if t['object']!=obj:
                continue
            for seed in (712,942):
                pair=[outputs[f'{series}-{seed}-{arm}'][idx] for arm in ('constant','joint')]
                require(all(r['id']==t['id'] for r in pair),'Wrong pair')
                items=[drive(x['text']) for x in pair]
                record=dict(id=t['id'],object=obj,seed=seed,grid=pin(str(vectors)),
                        files=[{k:v for k,v in item.items() if k!='values'} for item in items])
                eligible=[j for j,v in enumerate(items) if v['status']=='measured']
                if len(eligible)==2:
                    a,b=[x['values'] for x in items]
                    hit=alternative(True,a,b,golden)
                    miss=alternative(False,a,b,golden)
                    if hit and miss:
                        record.update(status='query',hit=hit,miss=miss)
                    else:
                        record.update(status='tie' if not hit else 'no_control',
                            fallback=min(eligible,key=lambda j:(items[j]['source'],j)))
                else:
                    record.update(status='single' if eligible else 'neither',fallback=eligible[0] if eligible else None)
                panel.append(record)
    require(len(panel)==2*len(tasks['test']),'Lost start')
    return panel


if __name__=='__main__':
    series=sys.argv[1]
    panel=compare(series,pool(series))
    save(REPORT/(series+'-panel.ndjson.gz'),panel)
    print(series,len(panel),Counter(x['status'] for x in panel))
