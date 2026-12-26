"""Score complete and local fixes on an alternate workload, retaining every rejection."""
from collections import Counter
from functools import lru_cache
from random import Random
import re
from . import applied,pins,whole
from .holdout import REPORT
from research.phase_vi.assets import pin,require
from ..archive import save


def pattern():
    rng=Random(79251)
    for i in range(4096):
        active=(i<320 or i>=2048 or i%13==2)
        data=(i*3 if i<512 else rng.randrange(256))
        flags=8192*(i%149==1 or i in (43,509,855,2031))+4096*(i%39==2)
        yield int(i in (0,281,1090,2011,2077,3308)),(data%256)+flags+(16384 if active else 0)


def select(get):
    for series in ('applied','appliedfull'):
        for r in get(series+'.ndjson.gz'):
            if r['run'].split('-')[-1] not in ('mixed','explicit'):
                continue
            for y,g in zip(r['result']['rows'],r['grade']['rows'],strict=True):
                if not y['id'].endswith('/boundary'):
                    continue
                obj,n,_=y['id'].split('/')
                line=y['text'].strip()
                require(y['id']==g['id'] and pin(line)==g['response'],'Modified answer')
                accepted=g['category'] in ('pass','mismatch')
                info=dict(run=r['run'],id=y['id'],object=obj,length=int(n),
                          original=g['category'],accepted=accepted)
                if not accepted:
                    yield info,None
                    continue
                src=applied.source(obj,line) if series=='applied' else line
                require(whole.permitted(src) and g['source']==pin(src),'Rejected replay')
                _,w,*_=applied.OBJECTS[obj]
                skeleton=re.sub(r'\bassign\s+'+w+r'\s*=[^;]*;','@HERE@',src)
                yield dict(info,source=pin(src),preserved=skeleton==applied.source(obj,'@HERE@')),src


def check(get):
    seq=list(pattern())
    @lru_cache(None)
    def oracle(key,n):
        return list(applied.oracle(key,n,seq))
    @lru_cache(None)
    def observed(src):
        return pins.simulate(whole.ports.strip_comments(src),seq)[0]
    for row,src in select(get):
        if not src:
            yield row
            continue
        obj,n=row['object'],row['length']
        expected=oracle(obj,n)
        alternate,=(oracle(obj,j) for j in applied.OBJECTS[obj][3] if j!=n)
        require(expected!=alternate,'No discrimination')
        actual=observed(src)
        errors=sum(u!=v for u,v in zip(actual,expected,strict=True))
        yield dict(row,errors=errors,opposite=actual==alternate,trace=pin(str(actual)))


def sample(get):
    # One execution may support multiple rollouts and more than one expected trace.
    seq=list(pattern())
    tb=pins.BENCH.replace('N',str(len(seq))).replace('module tb;', 'module monitor;')
    tb=tb.replace('"vec.hex"','"input.mem"').replace('Y %b','READ %b')
    mem=''.join(f'{r*65536+d:05x}\n' for r,d in seq)
    seen=set()
    for row,src in select(get):
        if not src or row['source'] in seen:
            continue
        seen.add(row['source'])
        text=whole.ports.strip_comments(src)
        obs,_=pins.simulate(text,seq)
        expected=list(applied.oracle(row['object'],row['length'],seq))
        yield dict(object=row['object'],label=row['original'],response=row['source'],source=pin(text),
                   id=row['id'],run=row['run'],vectors=pin(mem),bench=pin(tb),edges=len(seq),
                   errors=sum(a!=b for a,b in zip(obs,expected,strict=True)),trace=pin(str(obs)),
                   open=pin(str([format(v,'016b') for v in obs]))),text,tb,mem


def wave():
    from .qualification import files
    yield from sample(lambda name:files(name.removesuffix('.ndjson.gz')))


def audit(get,validate):
    rows=get('endpoint-audit.ndjson.gz')
    if validate:
        require(list(check(get))==rows,'Changed independent workload')
    by={}
    by_file={}
    for r,(meta,_) in zip(rows,select(get),strict=True):
        require(all(r[k]==v for k,v in meta.items()),'Incorrect sample')
        b=by.setdefault(r['run'],Counter())
        ok=r['original']=='pass'
        b.update(n=1,replayed=r['accepted'],passed=ok)
        if r['accepted']:
            b.update(lost=ok and r['errors']>0,alternate=r['opposite'],both=ok and not r['errors'],
                     compliant=ok and r['preserved'] and not r['errors'])
            require(by_file.setdefault(r['source'],r['trace'])==r['trace'],'One file, different behaviors')
    require(len(rows)==64,'Missing transfer group')
    result=dict(by_run=by,unique_files=len(by_file))
    if (REPORT/'endpoint-vcs.ndjson.gz').exists():
        receipts=get('endpoint-vcs.ndjson.gz')
        if validate:
            for (meta,*_),rec in zip(sample(get),receipts,strict=True):
                require(all(rec[k]==v for k,v in meta.items()),'Different compilation input')
        require(len(receipts)==len(by_file) and {r['response']:r['trace'] for r in receipts}==by_file,
                'Incomplete industrial mapping')
        result.update(industrial=len(receipts),agree=sum(r['open']==r['industrial'] for r in receipts))
    return result


if __name__=='__main__':
    from .qualification import files
    rows=list(check(lambda name:files(name.removesuffix('.ndjson.gz'))))
    save(REPORT/'endpoint-audit.ndjson.gz',rows)
    print(len(rows),len({r['source'] for r in rows if r['accepted']}))
