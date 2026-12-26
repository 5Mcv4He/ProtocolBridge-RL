"""Alternate workload and blind extraction, never choosing edits using terminal results."""
from collections import Counter
from functools import lru_cache
from random import Random
import re
from . import compound as c,literals
from .holdout import REPORT
from ..archive import save
from research.phase_vi.assets import require,pin


def events():
    # Exercise each dispatch address, blocked arbitration, admission saturation,
    # serial wrap, checksum tails and gaps at unrelated phase offsets.
    rng=Random(22968)
    for high in (False,True):
        yield 1,0
        for address in range(63,-1,-1):
            yield 0,0xc080+(address<<8)+rng.randrange(128)
            yield 0,0 if high else 0x8080
    for boundary in (29,30,34,35,39,40,44):
        yield 1,0
        for i in range(128):
            if i%9==1:
                yield 0,0
            yield 0,32768+int(i==boundary)*255
    for cutoff in (5,7,9):
        yield 1,0
        for i in range(64):
            yield 0,32768+int(i>=cutoff)*16384+8192*int(i%3==0)+11
    for i in range(1536):
        yield int(i%253==0),rng.randrange(65536) if i%11==0 else rng.randrange(4096)|32768


def extract(obj,v,d,text):
    x,a,b,_=c.BLOCKS[obj]
    region=c.source(obj,v,d)
    cleaned=c.whole.ports.strip_comments(text)
    for name in (a[0],b[0]):
        expr=r'\bassign\s+'+name+r'\s*=[^;]+;'
        lines=re.findall(expr,cleaned)
        if len(lines)!=1 or not literals.accept(lines[0],x,name):
            return
        region,n=re.subn(expr,lambda _:lines[0],region)
        require(n==1,'Faulty merge')
    return region


@lru_cache(None)
def observe(text):
    require(c.whole.permitted(text),'Policy failure')
    return c.pins.simulate(c.whole.ports.strip_comments(text),list(events()))[0]


@lru_cache(None)
def truth(obj,v):
    return list(c.predict(obj,v,events()))


def raw(get):
    for study in ('compound','coupled'):
        for run in get(study+'.ndjson.gz'):
            for y,g in zip(run['result']['rows'],run['grade']['rows'],strict=True):
                text=y['text'].strip()
                obj,v,d=y['id'].split('/')
                require(g['source']==pin(text) and y['id']==g['id'],'Submission drift')
                yield dict(run=run['run'],id=y['id'],object=obj,version=int(v),fault=int(d),
                           response=g['source'],original=g['category']),text


def checks(get):
    for meta,text in raw(get):
        doc=dict(meta)
        obj,v,d=meta['object'],meta['version'],meta['fault']
        start=c.source(obj,v,d)
        ref=truth(obj,v)
        before=observe(start)
        require((before==ref)==(not d),'Hidden fault on alternate panel')
        if meta['original'] in ('pass','mismatch'):
            actual=observe(text)
            old=[i for i,(a,b) in enumerate(zip(before,ref,strict=True)) if a!=b]
            new=[i for i,(a,b) in enumerate(zip(actual,ref,strict=True)) if a!=b]
            doc.update(trace=pin(str(actual)),old=len(old),errors=len(new),
                       first_removed=bool(old and old[0] not in new),
                       introduced=len(set(new)-set(old)),fixed=len(set(old)-set(new)))
        patch=extract(obj,v,d,text)
        if patch:
            doc['patch']=pin(patch)
            grade=c.check(obj,v,patch)
            doc['patched']=grade['category']=='pass' and observe(patch)==ref
        yield doc


def sample(get,records):
    seq=list(events())
    tb=c.pins.BENCH.replace('N',str(len(seq))).replace('module tb;', 'module monitor;')
    tb=tb.replace('"vec.hex"','"input.mem"').replace('Y %b','READ %b')
    mem=''.join(f'{r*65536+d:05x}\n' for r,d in seq)
    seen=set()
    choices=set()
    options=[]
    for (meta,text),doc in zip(raw(get),records,strict=True):
        require(all(doc[k]==v for k,v in meta.items()),'Study drift')
        if 'errors' not in doc:
            continue
        f=doc['fault']
        role=('preserved' if not doc['errors'] else 'regression') if not f else (
             ('double' if f==3 else 'single') if not doc['errors'] else
             ('tradeoff' if doc['first_removed'] and doc['introduced'] else 'failure'))
        changed=text!=c.source(doc['object'],doc['version'],f)
        options.append(((not changed,doc['response'],doc['run'],doc['id']),role,doc,text))
    for _,role,doc,text in sorted(options):
        key=doc['object'],role
        if key in choices or doc['response'] in seen:
            continue
        choices.add(key)
        seen.add(doc['response'])
        src=c.whole.ports.strip_comments(text)
        obs=observe(text)
        require(pin(str(obs))==doc['trace'],'Changed trace')
        yield dict(object=key[0],label=role,response=doc['response'],source=pin(src),
                   id=doc['id'],run=doc['run'],vectors=pin(mem),bench=pin(tb),edges=len(seq),
                   errors=doc['errors'],trace=doc['trace'],
                   open=pin(str([format(v,'016b') for v in obs]))),src,tb,mem


def frozen(name):
    from .qualification import files
    return files(name.removesuffix('.ndjson.gz'))


def wave():
    yield from sample(frozen,frozen('double-audit.ndjson.gz'))


def audit(get,validate):
    rows=get('double-audit.ndjson.gz')
    if validate:
        require(list(checks(get))==rows,'Alternate panel differs')
    by={}
    for (m,_),r in zip(raw(get),rows,strict=True):
        require(all(r[k]==v for k,v in m.items()),'Unlinked audit')
        b=by.setdefault(r['run'],{}).setdefault(str(r['fault']),Counter())
        ok=r['original']=='pass'
        first=r.get('first_removed',False)
        b.update(n=1,accepted='trace' in r,terminal=ok,retained=ok and not r['errors'],
                 first_removed=first,tradeoff=first and r['introduced']>0,
                 extracted='patch' in r,patched=r.get('patched',False),
                 rescued=r.get('patched',False) and not ok)
    result=dict(by_run=by,cycles=len(list(events())))
    if (REPORT/'double-vcs.ndjson.gz').exists():
        vcs=get('double-vcs.ndjson.gz')
        if validate:
            for (item,*_),r in zip(sample(get,rows),vcs,strict=True):
                require(all(item[k]==r[k] for k in item),'Different sample')
        result.update(jobs=len(vcs),roles=Counter(r['label'] for r in vcs),
                      agree=sum(r['industrial']==r['open'] for r in vcs))
    return result


if __name__=='__main__':
    save(REPORT/'double-audit.ndjson.gz',list(checks(frozen)))
