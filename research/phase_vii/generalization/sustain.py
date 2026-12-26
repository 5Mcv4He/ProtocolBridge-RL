"""Re-run unchanged and edited full responses against stable-pin traces.

Reference and initial versions are reconstructed from upstream frozen panels.
No adjustment to original scores or prompts.
"""
from collections import Counter
from functools import lru_cache
import sys
from . import rebuild,assembly,driver,returnrtl,repeat_edges as edge,probes
from .holdout import REPORT
from ..archive import save
from research.phase_vi.assets import pin,require


def records(series,get):
    if series=='rebuild':
        r,=get('rebuild-control.ndjson.gz')
        _,_,files=rebuild.dataset(r)
        cases={c.name:(m,c) for part,m,obj,c,_ in assembly.labels() if part=='test'}
        def entry(key):
            _,target,draft=files[key]
            return *cases[key.split('/')[0]],draft,target
    else:
        test,files=(driver.dataset() if series=='driver' else returnrtl.data())
        entry=files.__getitem__
    for run in get(series+'.ndjson.gz'):
        for ans,g in zip(run['result']['rows'],run['grade']['rows'],strict=True):
            text=ans['text'].strip()
            require(g['id']==ans['id'] and pin(text)==g.get('source',g.get('sha')),'Changed response')
            m,c,start,target=entry(ans['id'])
            cats=g.get('classes', [g.get('category')])
            safe=all(v in ('pass','transition_mismatch','edge_error') for v in cats)
            passed=g.get('passed',cats==['pass'])
            require(not passed or safe,'Pass without successful execution')
            yield dict(run=run['run'],id=ans['id'],family=c.family,task=c.name,
                mode=ans['id'].split('/')[-1],passed=passed,safe=safe,source=pin(text),initial=pin(start),
                same=text==start,target=pin(target)),m,c,start,target,text


def deltas(series,get):
    panels={}
    @lru_cache(None)
    def failures(name,text):
        ports,pins,w,_=panels[name]
        observed,_=probes.observe(ports,text,pins)
        return frozenset(i for i,(v,line) in enumerate(zip(observed,pins,strict=True)) if v!=line[-w:])
    for meta,m,c,start,target,text in records(series,get):
        if c.name not in panels:
            panels[c.name]=edge.repeated(m,c)
            require(not failures(c.name,target),'Target failed repeat stress')
        before=failures(c.name,start)
        row=dict(meta,before=len(before),first=min(before,default=None))
        if not meta['safe']:
            yield row
            continue
        try:
            after=failures(c.name,text)
        except ValueError as exc:
            if str(exc) not in ('Missing cycles','Compilation error'):
                raise
            yield dict(row,unresolved=True)
            continue
        yield dict(row,after=len(after),fixed=len(before-after),added=len(after-before),
                   first_fixed=bool(before and min(before) not in after),pattern=pin(str(sorted(after))))


def sample(series,get):
    items=get(series+'-retention.ndjson.gz')
    pool={}
    for row,raw in zip(items,records(series,get),strict=True):
        meta,m,c,start,target,text=raw
        require(all(row[k]==v for k,v in meta.items()),'Wrong task')
        if row['mode']=='clean' or row['same'] or 'after' not in row:
            continue
        label='success' if row['passed'] else 'regression' if row['added'] else 'failure'
        key=(c.family,label,row['source'] if label=='success' else '')
        rank=(-row['first_fixed'],-row['fixed'],row['source'])
        if key not in pool or rank<pool[key][0]:
            pool[key]=(rank,m,c,row,text)
    seen=set()
    for (fam,label,_),(_,m,c,row,text) in sorted(pool.items()):
        if row['source'] in seen:
            continue
        seen.add(row['source'])
        ports,pins,w,_=edge.repeated(m,c)
        tb,vec=probes.bench(ports,pins)
        tb=tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
        values,_=probes.observe(ports,text,pins)
        expected=[r[-w:] for r in pins]
        require(sum(u!=v for u,v in zip(values,expected,strict=True))==row['after'],'Changed failure mask')
        yield dict(object=c.name,label=label,source=pin(text),bench=pin(tb),vectors=pin(vec),
                   edges=len(pins),errors=row['after'],expected=pin(str(expected)),open=pin(str(values))),text,tb,vec


def wave():
    from .qualification import files
    yield from sample(sys.argv[1],lambda name: files(name.removesuffix('.ndjson.gz')))


def audit(series,get,validate):
    prior=get(series+'-retention.ndjson.gz')
    if validate:
        require(list(deltas(series,get))==prior,'Retention drift')
    by={}
    for r,raw in zip(prior,records(series,get),strict=True):
        require(all(r[k]==v for k,v in raw[0].items()),'Wrong task')
        b=by.setdefault(r['run'],{}).setdefault('clean' if r['mode']=='clean' else 'defective',Counter())
        b.update(n=1,actual_pass=r['passed'],copies=r['same'],observable=r['before']>0)
        if 'after' in r:
            require(r['before']-r['fixed']+r['added']==r['after'],'Error accounting')
            b.update(observed=1,first_gone=r['first_fixed'],new_error=r['added']>0,
                     tradeoff=r['first_fixed'] and r['added']>0,confirmed=r['passed'] and not r['after'])
    out=dict(results=by)
    if (REPORT/(series+'-vcs.ndjson.gz')).exists():
        receipts=get(series+'-vcs.ndjson.gz')
        rejected=series+'-generated-rejection.ndjson.gz'
        refusals=get(rejected) if (REPORT/rejected).exists() else []
        if refusals:
            require(all(r['code']>0 and r['reason']=='incompatible_procedural_drivers'
                        for r in refusals),'Unclassified refusal')
            out['industrial_refusal']=len(refusals)
        if validate:
            by_source={r['source']:r for r in receipts+refusals}
            require(len(by_source)==len(receipts)+len(refusals),'Duplicate selected source')
            for meta,*_ in sample(series,get):
                receipt=by_source.pop(meta['source'])
                require(all(receipt[k]==v for k,v in meta.items()),'Industrial selection drift')
            require(not by_source,'Unmatched industrial result')
        out['vcs']=dict(jobs=len(receipts),agree=sum(r['open']==r['industrial'] for r in receipts),
                        roles=dict(Counter(r['label'] for r in receipts)))
    return out


if __name__=='__main__':
    from .qualification import files
    name=sys.argv[1]
    data=list(deltas(name,lambda n:files(n.removesuffix('.ndjson.gz'))))
    save(REPORT/(name+'-retention.ndjson.gz'),data)
    print(len(data),Counter((r['passed'],r.get('after',-1)==0) for r in data))
