"""Can matched data prevent using polarity or the internal signal name as a shortcut?"""
from collections import Counter
from pathlib import Path
import re
import sys
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write
from . import holdpins as fresh,wiring,assembly,contracts,rebuild

NAMES=('mux_ctl','path_bit')
TAGS=('original','neutral','swapped')


def transform(src,name,alias,negative,low):
    head,body=src.split(';',1)
    require(alias not in src,'Alias already bound')
    alias_read='('+('!' if negative else '')+alias+')'
    body,n=re.subn(r'\b'+name+r'\b',alias_read,body)
    require(n==1,'Unexpected use')
    return head+';\nwire '+alias+' = '+('!' if negative!=low else '')+name+';'+body


def train(validate=False):
    groups=dict(direct=[],balanced=[])
    checks=[]
    counter=Counter()
    for part,m,obj,c,src in assembly.labels():
        if part!='fit' or counter[obj]>=2:
            continue
        counter[obj]+=1
        i=sum(counter.values())-1
        name=wiring.PINS[obj]
        if validate:
            panels=list(wiring.panels(m,c,name))
        for j,alias in enumerate(NAMES):
            start=(i+i//2+j)%2
            for arm,table in groups.items():
                negative=bool((i+j)%2 and arm=='balanced')
                candidates=[transform(src.strip(),name,alias,negative,k) for k in (0,1)]
                for want,answer in enumerate(candidates):
                    table.append(dict(prompt=wiring.message(candidates[start],name,not want),answer=answer))
                    if validate:
                        checked=rebuild.diagnostic(contracts.verifier(m,c),answer)
                        require(all(r['category']==('pass','transition_mismatch')[want] for r in checked),
                                'Unaccepted transform '+obj+str(checked))
                        scores=wiring.grade_one(c,answer,panels)
                        require(all(v[want]==0 and v[1-want]>0 for v in scores.values()),'Alias mismatch')
                        checks.append(dict(task=c.name,arm=arm,source=pin(answer),low=want,
                                           negative=negative,initial=start,scores=scores))
    require(len(counter)==8 and all(len(rows)==len({x['prompt'] for x in rows})==64
                                  for rows in groups.values()),'Prompt count drift')
    return groups,checks


def rename(text,inv,tag):
    word=('perform','inhibit')[inv]
    target=dict(original=word,neutral='link_q',swapped=('inhibit','perform')[inv])[tag]
    return re.sub(r'\b'+word+r'\b',target,text)


def data():
    rows=[]
    for tag in TAGS:
        for item in fresh.data()['test']:
            rows.append(dict(item,id=tag+'/'+item['id'],prompt=rename(item['prompt'],item['inv'],tag)))
    require(len({x['prompt'] for x in rows})==96,'Prompt collision')
    return dict(test=rows)


def grade(answers):
    results=[]
    for t,y in zip(data()['test'],answers,strict=True):
        require(t['id']==y['id'],'Changed identity')
    for j,tag in enumerate(TAGS):
        batch=answers[j*32:(j+1)*32]
        raw=fresh.grade([dict(r,id=r['id'].split('/',1)[1]) for r in batch])['rows']
        for g,y,t in zip(raw,batch,fresh.data()['test'],strict=True):
            goal=[rename(fresh.body(t['object'],t['inv'],low),t['inv'],tag) for low in (0,1)]
            src=y['text'].strip()
            results.append(dict(g,id=y['id'],same=src==goal[t['start']],exact=src==goal[t['desired']]))
    return dict(rows=results)


def controls():
    cases=[]
    for t in data()['test']:
        src=fresh.body(t['object'],t['inv'],t['start'])
        cases.append(dict(id=t['id'],text=rename(src,t['inv'],t['id'].split('/')[0])))
    checks=grade(cases)['rows']
    require(all(r['same'] and len(r['checks'])==2 and r['passed']==r['exact']
                and all(bool(v['bad'])!=r['exact'] for v in r['checks']) for r in checks),'Weak control')
    return checks


def analysis(runs,control,validate):
    from .review import model
    fit,checks=train(validate)
    if validate:
        require(control==dict(train=checks,test=controls()),'Controls drift')
    names={f'aliases-{s}-{arm}' for s in (712,942) for arm in fit}
    require(len(runs)==4 and names=={r['run'] for r in runs},'Unexpected fits')
    test=data()
    out={}
    for r in runs:
        x=model(r,{'aliases-fit.json':fit,'aliases-test.json':test},'module_fit')
        cfg=x['plan']
        require(cfg['size']=='15' and cfg['max_tokens']==cfg['short_tokens']==1280
                and cfg['lr']==5e-5 and 'adapter' not in cfg and
                r['run']==f"aliases-{cfg['seed']}-{cfg['arm']}",'Training mismatch')
        if validate:
            require(grade(x['rows'])==r['grade'],'Test drift')
        stats={}
        same_name={}
        variants={}
        for t,y,g in zip(test['test'],x['rows'],r['grade']['rows'],strict=True):
            require(t['id']==y['id']==g['id'] and g['source']==pin(y['text'].strip()),'Changed submission')
            tag,k=t['id'].split('/',1)
            b=stats.setdefault(tag,Counter())
            b.update(n=1,success=g['passed'],exact=g['exact'],copied=g['same'])
            b['negative' if t['inv'] else 'positive']+=g['passed']
            b['kept' if t['start']==t['desired'] else 'fixed']+=g['passed']
            same_name.setdefault((tag,k[:-1]),[]).append(g['passed'])
            variants.setdefault(k[:-1],[]).append(g['passed'])
        for (tag,k),values in same_name.items():
            stats[tag]['both']+=int(all(values))
        stats['all_names_and_requirements']=sum(all(v) for v in variants.values())
        out[r['run']]=stats
    return out


if __name__=='__main__':
    d=Path(sys.argv[1])
    if len(sys.argv)>2:
        fit,checks=train(True)
        write(d/'aliases-check.json',dict(train=checks,test=controls()))
        write(d/'aliases-fit.json',fit)
        write(d/'aliases-test.json',data())
    else:
        g=grade(read(d/'result.json')['rows'])
        write(d/'grade.json',g)
        print(d.name,Counter(r['id'].split('/')[0] for r in g['rows'] if r['passed']))
