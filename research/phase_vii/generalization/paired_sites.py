"""Matched file-level differences. Seeds share test files and are never pooled as sources."""
from . import native,compound,applied
from .review import paired_difference
from research.phase_vi.assets import require


def pair(rows,a,b):
    ids=[r['id'] for r in rows]
    require(len(ids)==len(set(ids)) and set(ids)==set(a)==set(b),'Unmatched response identity')
    left=[a[k] for k in ids]
    right=[b[k] for k in ids]
    return dict(n=len(ids),left=sum(left),right=sum(right),**paired_difference(rows,left,right))


def records(series,runs):
    if series in ('native','inline'):
        rows=native.data()['test']
        def group(t):
            return t['group'],t['id'].split('/',1)[1]
    elif series in ('compound','coupled'):
        rows=compound.data()['test']
        def group(t):
            k,_,fault=t['id'].split('/')
            return k,'fault'+fault
    else:
        rows=applied.data(series=='appliedfull')['test']
        def group(t):
            k,_,mode=t['id'].split('/')
            return k,mode
    out={}
    for run in runs:
        if run['run'].endswith(('-base','-copy')):
            continue
        _,seed,arm=run['run'].split('-')
        for t,r in zip(rows,run['grade']['rows'],strict=True):
            require(t['id']==r['id'],'Unmatched paired score')
            family,stratum=group(t)
            by=out.setdefault(stratum,{})
            slot=by.setdefault(t['id'],dict(group=family,id=t['id'],outcomes={}))
            slot['outcomes'][seed,arm]=r['category']=='pass'
    return out


def effects(series,runs):
    a,b=('single','together') if series=='coupled' else ('explicit','mixed')
    answer={}
    for stratum,by in records(series,runs).items():
        selected=list(by.values())
        item=answer[stratum]=dict(left_arm=a,right_arm=b)
        for key,seeds in [('712',['712']),('942',['942']),('both_seeds',['712','942'])]:
            def passed(arm):
                return {k:all(r['outcomes'][s,arm] for s in seeds) for k,r in by.items()}
            item[key]=pair(selected,passed(a),passed(b))
    return answer
