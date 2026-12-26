"""Offline format intervention. Never consult a test to select an edit."""
from collections import Counter
import re
from research.phase_vi.assets import pin,require
from . import bounds,literals,whole,wiring,holdpins


def assignment(text,identifier):
    # Ignore comments and require exactly one bounded gate expression.
    lines=re.findall(r'\bassign\s+in_region\s*=[^;]*;',whole.ports.strip_comments(text))
    return lines[0] if len(lines)==1 and literals.accept(lines[0],identifier,bounds.D) else None


def substitute(runs,prior=None):
    cases={k:(c,m,r,s) for k,m,c,r,s in bounds.cases()}
    results=[]
    seen={}
    for run in runs:
        for ans,g in zip(run['result']['rows'],run['grade']['rows'],strict=True):
            name=g['id']
            key=name.rsplit('/',1)[0]
            text=ans['text'].strip()
            require(name==ans['id'] and g['source']==pin(text),'Changed input')
            line=assignment(text,cases[key][2][2])
            row=dict(run=run['run'],id=name,source=g['source'],gate=line,module=g['passed'])
            if line is not None:
                if prior is not None:
                    original=prior[len(results)]
                    require(all(original[k]==v for k,v in row.items()),'Response drift')
                    row['check']=original['check']
                else:
                    if (key,line) not in seen:
                        seen[key,line]=bounds.value(*cases[key],line)
                    row['check']=seen[key,line]
                require(row['check']['answer']==pin(line),'Wrong edit')
                if 'source' in row['check']:
                    require(row['check']['source']==pin(cases[key][3].replace('@GATE@',line)),
                            'Unexpected wrapper')
            results.append(row)
    return results


def audit(runs,get,validate):
    old=get('splice.ndjson.gz')
    require(substitute(runs,None if validate else old)==old,'Projection drift')
    by={}
    for r in old:
        b=by.setdefault(r['run'],{}).setdefault(r['id'].split('/')[-1],Counter())
        checker=r.get('check',{})
        ok=checker.get('passed',False)
        b.update(n=1,supplied=r['gate'] is not None,module=r['module'],splice=ok,
                 rescue=ok and not r['module'],lost=r['module'] and not ok)
    return by


def naive(src,name,low):
    """Assume that a pin always controls a positive internal enable."""
    head,body=src.split(';',1)
    # A local wire alias may also occur in its declaration, which is preserved.
    d=re.compile(r'\bwire\s+'+name+r'\s*=[^;]*;')
    decl=d.search(body)
    start=decl.end() if decl else 0
    patched,n=re.subn(r'!?\b'+name+r'\b',('!' if low else '')+name,body[start:])
    require(n==1,'Pin used more than once')
    return head+';'+body[:start]+patched


def shortcut():
    stats={}
    for part,_,obj,c,src in wiring.assembly.labels():
        name=wiring.PINS[obj]
        src=src.strip()
        alt=wiring.invert(src,name)
        b=stats.setdefault(part,Counter())
        for i,text in enumerate([src,alt]):
            for j,target in enumerate([src,alt]):
                answer=naive(text,name,j)
                require(answer in (src,alt),'Unknown control')
                b.update(n=1,exact=answer==target)
    for row in holdpins.data()['test']:
        obj,i,start,desired=(row[k] for k in ('object','inv','start','desired'))
        name=holdpins.DEVICES[obj][0]
        files=[holdpins.body(obj,i,k) for k in (0,1)]
        answer=naive(files[start],name,desired)
        require(answer in files,'Unknown active level')
        b=stats.setdefault('inverted' if i else 'direct',Counter())
        b.update(n=1,exact=answer==files[desired])
    return stats


if __name__=='__main__':
    from .qualification import files
    from .holdout import REPORT
    from ..archive import save
    save(REPORT/'splice.ndjson.gz',substitute(files('returnrtl')))
