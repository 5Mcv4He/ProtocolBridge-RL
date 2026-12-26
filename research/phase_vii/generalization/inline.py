"""Vary training layout while keeping all accumulator operations and intervals."""
from collections import Counter
from pathlib import Path
import re
import sys
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write
from . import native,returnrtl,pins,interval


def training(validate=False):
    rows=returnrtl.synthetic()[0]['mixed']
    result={'explicit':[],'mixed':[]}
    controls=[]
    for i,row in enumerate(rows):
        gold=row['answer']
        a=re.search(r'wire \[(\d+):0\] (\w+) = d\[',gold)
        width,x=int(a[1])+1,a[2]
        line=re.search(r'assign (\w+) = (\w+ >= (\d+) && \w+ <= (\d+));\n',gold)
        lo,hi=map(int,line.group(3,4))
        pred=line[2]
        prefix=(gold[:line.start()]+gold[line.end():]).replace('wire '+line[1]+';\n','')
        old='d[8] && '+line[1]
        require(prefix.count(old)==1 and x in pred,'Unexpected controller')
        answer=prefix.replace(old,'d[8] && ('+pred+')')
        draft=answer.replace(pred,f'{x} == {lo}')
        for group,items in result.items():
            mode='boundary' if group=='mixed' and i%2 else 'inclusive'
            desc=interval.requirement(x,lo,hi,mode).replace('6-bit',str(width)+'-bit')
            items.append(dict(prompt=native.request(draft,x,lo,'native',desc),answer=answer))
        if validate:
            seq,expected=returnrtl.independent(i,width,lo,hi)
            fixed=pins.simulate(answer,seq)[0]
            broken=pins.simulate(draft,seq)[0]
            require(fixed==expected and broken!=expected,'Invalid training signal')
            controls.append(dict(index=i,behavior=pin(str(expected)),initial=pin(draft),fixed=pin(answer),
                                 errors=sum(u!=v for u,v in zip(expected,broken,strict=True))))
    return result,controls


def analysis(runs,get,validate):
    from .review import model
    controls,=get('inline-control.ndjson.gz')
    fit,records=training(validate)
    require([r['behavior'] for r in controls]==[r['behavior'] for r in get('returnrtl-control.ndjson.gz')[0]],
            'Training task drift')
    if validate:
        require(records==controls,'Control drift')
    parents={r['run'].replace('returnrtl','inline'):r['result'] for r in get('returnrtl.ndjson.gz')
             if r['run'].split('-')[-1] in fit}
    require(len(runs)==4 and {r['run'] for r in runs}==set(parents),'Incomplete experiment')
    test=native.data()
    out={}
    for r in runs:
        key=r['run']
        x=model(r,{'inline-fit.json':fit,'native-test.json':test},'module_fit')
        parent=parents[key]
        cfg=x['plan']
        for attr in ['seed','size','lr','arm','max_tokens','short_tokens']:
            require(cfg[attr]==parent['plan'][attr],'Training mismatch')
        require(x['weights']==parent['weights'] and 'start' not in cfg,'Wrong model')
        if validate:
            require(native.grade(x['rows'])==r['grade'],'Grade changed')
        for t,y,b in zip(test['test'],x['rows'],r['grade']['rows'],strict=True):
            require(t['id']==b['id']==y['id'] and b['source']==pin(y['text'].strip()),'Reply changed')
            counts=out.setdefault(key,{}).setdefault(t['id'].split('/',1)[1],Counter())
            counts.update(n=1,copy=b.get('copied',False),length=y['stop']=='length',
                          observed_pass=b.get('terminal')=='pass')
            counts[b['category']]+=1
    return out


if __name__=='__main__':
    dest=Path(sys.argv[1])
    fit,checks=training(True)
    write(dest/'inline-fit.json',fit)
    write(dest/'inline-check.json',checks)
