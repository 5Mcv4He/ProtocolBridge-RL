"""Conservative classification: only exact insertion or deletion of unary !/~."""
from collections import Counter
from . import rebuild,wiring
from research.phase_vi.assets import require


def removed(original,revised):
    if len(original)<=len(revised):
        return False
    j=0
    for i,k in enumerate(original):
        if j<len(revised) and k==revised[j]:
            j+=1
        elif k not in '!~' or original[i:i+2]=='!=':
            return False
    return j==len(revised)


def kind(a,b):
    if a==b:
        return 'copied'
    if removed(a,b):
        return 'deletion'
    if removed(b,a):
        return 'insertion'
    return 'other'


def changes(runs,control=None):
    if control is not None:
        _,_,starts=rebuild.dataset(control)
    else:
        _,_,starts,_=wiring.dataset()
    out={}
    for run in runs:
        info={}
        for r,y in zip(run['grade']['rows'],run['result']['rows'],strict=True):
            key=r['id']
            require(y['id']==key,'Statement misalignment')
            original=starts[key][2]
            expected=starts[key][1 if control is not None else 3]
            task='retain' if expected==original else ('shorten' if len(expected)<len(original) else
                 'lengthen' if len(expected)>len(original) else 'balanced')
            op=kind(original,y['text'].strip())
            b=info.setdefault(task,Counter())
            b.update(n=1,success=r['passed'])
            b[op]+=1
            b[op+'_pass']+=r['passed']
        out[run['run']]=info
    return out


def lin(runs,control):
    _,_,cases=rebuild.dataset(control)
    key='lin_service_classic_drain_design_v1/one'
    _,expected,_=cases[key]
    require('input logic [7:0] octet,' in expected and 'wire [7:0] reduced =' in expected,
            'Signal width changed')
    other=expected.replace('!(octet == ~reduced)','!(~octet == reduced)')
    require(other!=expected,'Unexpected reference')
    ids=[]
    for run in runs:
        for y,r in zip(run['result']['rows'],run['grade']['rows'],strict=True):
            if y['id']==key and r['passed'] and y['text'].strip()==other:
                ids.append(run['run'])
    require(len(ids)==2 and all(n.endswith('repair') for n in ids),'Changed LIN evidence')
    seen=0
    for x in range(256):
        for y in range(256):
            require((x==(255^y))==((255^x)==y),'Different complements')
            seen+=1
    return dict(rows=ids,operand_pairs=seen)
