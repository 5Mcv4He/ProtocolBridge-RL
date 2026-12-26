"""Identify compatible observable edits, never infer private reasoning from a trace."""
from collections import Counter
import re
from . import native,compound as c,reorder,double_review as extra
from research.phase_vi.assets import require,pin
from .holdout import REPORT
from ..archive import save


def gates(text,obj):
    x,a,b,_=c.BLOCKS[obj]
    clean=c.whole.ports.strip_comments(text)
    out=[]
    for name in (a[0],b[0]):
        expr=re.findall(r'\bassign\s+'+name+r'\s*=\s*([^;]+);',clean)
        if len(expr)!=1:
            return
        values=native.values(x,6,expr[0])
        if values is None or not set(values)<={0,1}:
            return
        out.append(tuple(i for i,x in enumerate(values) if x))
    return tuple(out)


def alternatives(tag,obj,v):
    _,flip,swap,roles=next(r for r in reorder.CONDITIONS if r[0]==tag)
    _,a,b,_=c.BLOCKS[obj]
    starts=[a[1],b[1]]
    ends=[a[v+2],b[3-v]]
    written=[x+int(role=='b') for x,role in zip(ends,roles,strict=True)]
    def spans(lo,hi):
        return tuple(tuple(range(l,h+1)) for l,h in zip(lo,hi,strict=True))
    expected=spans(starts,ends)
    yield 'correct',expected
    if flip!=swap:
        yield 'by_position',spans(starts[::-1],ends[::-1])
        yield 'end_by_position',spans(starts,ends[::-1])
    if 'i' in roles:
        yield 'subtract_one',spans(starts,[k-1 for k in written])
    if 'b' in roles:
        yield 'copy_number',spans(starts,written)


def record(runs):
    for run in runs:
        for y,g in zip(run['result']['rows'],run['grade']['rows'],strict=True):
            text=y['text'].strip()
            require(pin(text)==g['source'] and g['id']==y['id'],'Unlinked source')
            tag,obj,num=g['id'].split('/')
            v=int(num)
            obs=gates(text,obj)
            row=dict(run=run['run'],id=g['id'],source=g['source'],original=g['category'],pairs=None)
            if obs is not None:
                options=list(alternatives(tag,obj,v))
                require(len(set(z for _,z in options))==len(options),'Ambiguous account')
                row.update(pairs=[list(x) for x in obs],compatible=next(
                    (k for k,z in options if z==obs),'other'))
            if 'errors' in g:
                got=extra.observe(text)
                expected=extra.truth(obj,(v,1-v))
                row.update(held=got==expected,wave=pin(str(got)))
            yield row


def audit(runs,records,validate):
    if validate:
        require(list(record(runs))==records,'Incorrect mechanism')
    out={}
    stable={}
    seen=[(r['run'],g) for r in runs for g in r['grade']['rows']]
    for (key,g),r in zip(seen,records,strict=True):
        require((key,g['source'],g['id'],g['category'])==
                (r['run'],r['source'],r['id'],r['original']),'Unlinked audit')
        tag,obj,num=g['id'].split('/')
        success=r.get('held',False) and g['category']=='pass'
        b=out.setdefault(key,{}).setdefault(tag,Counter())
        b.update(n=1,system=success,lost=g['category']=='pass' and not success,
                 both=success and r.get('compatible')=='correct')
        b[r.get('compatible','unresolved')]+=1
        stable.setdefault((key,obj),[]).append(success)
    for (key,obj),values in stable.items():
        require(len(values)==12,'Missing sibling')
        out[key].setdefault('all_conditions',[]).extend([obj] if all(values) else [])
    return out


if __name__=='__main__':
    import sys
    from .qualification import files
    name=sys.argv[1]
    require(name in ('reorder','vary','permute','endpoint'),'Unknown study')
    save(REPORT/(name+'-rules.ndjson.gz'),list(record(files(name))))
