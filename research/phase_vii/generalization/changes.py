"""Compare repaired and previously correct cycles on complete, identically driven episodes."""
from pathlib import Path
from collections import Counter
import sys
from research.phase_vi.assets import pin,require
from ..archive import save
from .holdout import REPORT
from .systems import targets,TARGETS,statement,invert,panel
from .paired import pairs,extract
from .probes import observe
from .freeze import project


def material(dual,external):
    if external:
        from . import replication
        require(dual,'Only joint repairs in the second panel')
        return replication.build()['test'],replication.systems,replication.SITES
    return (pairs() if dual else panel())['test'],targets,TARGETS


def recheck(runs,dual,external=False):
    test,collection,sites_by_object=material(dual,external)
    cache={}
    records=[]
    for family,c,g,legal in collection():
        ref=c.source(legal[0])
        vectors=g.steps.material(c,'heldout')[1].splitlines()
        alt=c.source(legal[1])
        golden,elapsed=observe(c,alt,vectors)
        require(all(x.endswith(y) for x,y in zip(vectors,golden,strict=True)),'Alternate disagreement')
        def trace(src):
            key=pin(src)
            if key not in cache:
                observed,seconds=observe(c,src,vectors)
                errors={i for i,(a,b) in enumerate(zip(observed,golden,strict=True)) if a!=b}
                cache[key]=(errors,pin(str(observed)),seconds)
            return cache[key]
        for run in runs:
            responses=run['result']['rows']
            grades=run['grade']['rows' if dual else 'single']
            for r,answer,grade in zip(test,responses,grades,strict=True):
                if r['object']!=c.family:
                    continue
                require(r['id']==answer['id']==grade['id'],'Sequence drift')
                if grade['category'] not in ('pass','transition_mismatch','grid_disagreement','disagreement'):
                    continue
                sites=sites_by_object[c.family]
                if dual:
                    fields=sites
                    loci=list(map(int,r['id'].split('/')[1])) if external else r['loci']
                    patches=extract(answer['text'],[s[0] for s in sites],ref)
                    score=grade['scores'][1]
                else:
                    fields=[s for s in sites if s[0]==r['signal']]
                    loci=[1 if r['locus']=='front' else 2]
                    patches=[answer['text'].strip()]
                    score=grade['independent']
                init=candidate=ref
                for field,k,patch in zip(fields,loci,patches,strict=True):
                    old=statement(ref,field[0])
                    init=init.replace(old,invert(old,field[k]))
                    candidate=candidate.replace(old,patch)
                require(pin(init)==r['source'] and pin(candidate)==grade.get('sha',grade.get('source')),
                        'Wrong source')
                before,original,_=trace(init)
                after,output,_=trace(candidate)
                require(before and score==int(not after),'Regrade disagreement')
                records.append(dict(run=run['run'],id=r['id'],object=c.family,alternate=pin(alt),
                    events=len(vectors),previous=original,current=output,before=len(before),after=len(after),
                    removed=len(before-after),added=len(after-before),first_fixed=min(before) not in after))
    return dict(records=records,observations=len(cache),seconds=sum(e[2] for e in cache.values()))


if __name__=='__main__':
    root=Path(sys.argv[1])
    study=sys.argv[2]
    jobs=[item.split(':')[0] for item in (root/(study+'.run')).read_text().split()]
    result=recheck([project(root,job) for job in jobs],study=='twin')
    save(REPORT/(study+'-changes.ndjson.gz'),[result])
    print(study,len(result['records']),result['observations'],round(result['seconds'],1),
          Counter((x['first_fixed'],x['added']>0) for x in result['records']))
