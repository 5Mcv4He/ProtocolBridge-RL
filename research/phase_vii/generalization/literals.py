"""H25 second opinion. Parse sized constants before screening the identifier set."""
import re
import json
import gzip
from collections import Counter
from . import interval
from .holdout import REPORT
from ..archive import save
from research.phase_vi.assets import require

WORD=re.compile(r"\b(?:[1-9]|[12][0-9]|3[0-2])'(?:[dD][0-9]+|[hH][0-9a-fA-F]+|[bB][01]+)\b")


def accept(line,x,dst):
    # Only the screen sees placeholders. Icarus always gets the original text.
    return len(line)<=220 and interval.admissible(WORD.sub('0',line),x,dst)


def controls():
    cases=[]
    for t in interval.tasks()['test']:
        x,dst=interval.names(t['object'])
        hi=t['hi']-int(t['role']=='boundary')
        text=f"assign {dst} = {x} >= 6'd{t['lo']} && {x} <= 6'd{hi};"
        require(not interval.admissible(text,x,dst) and accept(text,x,dst),'Control failed')
        cases.append(dict(id=t['id'],text=text))
    data=interval.verify(cases,accept)
    for c,r in zip(interval.tasks()['test'],data['rows'],strict=True):
        require(r['passed']==(c['role']!='boundary') and
                (r['passed'] or r['errors']==[c['hi']] and r['checks']==['transition_mismatch']*2),
                'Masked literal error')
    return data


def replay(runs):
    return [{'run':r['run'],'grade':interval.verify(r['result']['rows'],accept)} for r in runs]


def audit(runs,corrected,control,validate):
    if validate:
        require(controls()==control and replay(runs)==corrected,'Literal review drift')
    delta=[]
    by={}
    for old,new in zip(runs,corrected,strict=True):
        require(old['run']==new['run'],'Changed learner')
        stats=Counter()
        for t,x,y in zip(interval.tasks()['test'],old['grade']['rows'],new['grade']['rows'],strict=True):
            require(x['id']==y['id']==t['id'] and x['answer']==y['answer'],'Changed response')
            if x!=y:
                require(x['category']=='invalid' and not x['passed'],'Regression')
                delta.append(dict(run=new['run'],id=y['id'],passed=y['passed'],category=y['category']))
            if t['role']=='inferred':
                stats['pass']+=y['passed']
                if t['object']==interval.REAL:
                    stats['swd']+=y['passed']
                    if t['lo']==33:
                        stats['original']=int(y['passed'])
        by[new['run']]=dict(stats)
    return dict(changed=delta,inferred=by,restored=sum(r['passed'] for r in delta))


if __name__=='__main__':
    with gzip.open(REPORT/'interval.ndjson.gz') as f:
        runs=[json.loads(line) for line in f]
    panel=controls()
    rows=replay(runs)
    print(audit(runs,rows,panel,False))
    save(REPORT/'literals.ndjson.gz',rows)
    save(REPORT/'literals-control.ndjson.gz',[panel])


def industrial():
    from . import probes
    from research.phase_vi.assets import pin
    old=interval.parent()
    c,=[c for c in interval.bits.audit.design.objects() if c.name=='collector_padded_device_v1']
    grid,cases,ports=interval.bits.tests(c)
    tb,vec=probes.bench(ports,grid)
    tb=tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
    expected=[v[-35:] for v in grid]
    docs=[]
    for name in ('interval','literals'):
        with gzip.open(REPORT/(name+'.ndjson.gz')) as f:
            docs.append(list(map(json.loads,f)))
    grouped={}
    for row,review in zip(*docs,strict=True):
        for out,g,h in zip(row['result']['rows'],row['grade']['rows'],review['grade']['rows'],strict=True):
            if g==h:
                continue
            _,low,_,_=g['id'].split('/')
            src=interval.render(interval.REAL,int(low),out['text'].strip(),old)
            require(pin(src)==h['source'],'Different assembly')
            info=grouped.setdefault(src,dict(success=h['passed'],runs=[],system=h['checks']==['pass']*2))
            info['runs'].append(row['run']+'/'+h['id'])
    for src,r in grouped.items():
        obs,_=probes.observe(ports,src,grid)
        errors=sum(a!=b for a,b in zip(obs,expected,strict=True))
        require(r['system']==(errors==0),'Extra verification disagreement')
        yield dict(object=c.name,label='review',strict=r['success'],runs=r['runs'],source=pin(src),bench=pin(tb),
                   vectors=pin(vec),edges=len(grid),errors=errors,expected=pin(str(expected)),
                   open=pin(str(obs))),src,tb,vec


def compare(changed,receipts,validate):
    require(sorted(v for r in receipts for v in r['runs'])==sorted(v['run']+'/'+v['id'] for v in changed)
            and all(r['open']==r['industrial'] for r in receipts),'Incomplete literal crosscheck')
    if validate:
        for (m,*_),r in zip(industrial(),receipts,strict=True):
            require(all(r[k]==v for k,v in m.items()),'Changed literal program')
    return dict(jobs=len(receipts),passing_files=sum(not r['errors'] for r in receipts),strict=sum(r['strict'] for r in receipts),
                edges_each=receipts[0]['edges'])
