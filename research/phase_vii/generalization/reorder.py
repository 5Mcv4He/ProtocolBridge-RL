"""Independent recombination. Description order and code order need not agree."""
from collections import Counter
from pathlib import Path
import re
import sys
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write
from . import compound as c,coupled,interval

CONDITIONS=[
    ('standard',False,False,'bb'),
    ('reverse',True,False,'bb'),
    ('code',False,True,'bb'),
    ('parallel',True,True,'bb'),
    ('direct',False,False,'ii'),
    ('opposite',True,False,'ib')]


def swap_gates(text):
    lines=text.splitlines()
    start,= [i for i,s in enumerate(lines) if s.startswith('assign ') and i+2<len(lines)
             and lines[i+2].startswith('assign ')]
    p=start-1
    require(all(lines[j].startswith('wire ') for j in (p,p+2)),'Wrong gate block')
    return '\n'.join(lines[:p]+lines[p+2:p+4]+lines[p:p+2]+lines[p+4:])


def describe(x,row,version,role):
    return row[0]+': '+interval.requirement(x,row[1],row[2+version],
                                            'boundary' if role=='b' else 'inclusive')


def data():
    out=[]
    for tag,flip,swap,roles in CONDITIONS:
        for name,(x,a,b,_) in c.BLOCKS.items():
            for v in (0,1):
                draft=c.source(name,v,3)
                if swap:
                    draft=swap_gates(draft)
                desc=[describe(x,a,v,roles[0]),describe(x,b,1-v,roles[1])]
                prompt=draft+'\n'+'\n'.join(desc[::-1] if flip else desc)+instruction()
                out.append(dict(id=f'{tag}/{name}/{v}',prompt=prompt,starter=pin(draft)))
    require(len(set(t['prompt'] for t in out))==48,'Duplicated task')
    return dict(test=out)


def instruction():
    return ('\nReview both assignments. Either, neither or both may only accept '
            'the first position. Restore the required ranges. Change nothing else. Return the entire module.')


def reference(name,v):
    _,a,b,_=c.BLOCKS[name]
    direct=c.source(name,v)
    old=f'<= {b[2+v]};'
    require(direct.count(old)==1,'Ambiguous change')
    return direct.replace(old,f'<= {b[3-v]};')


def controls():
    out=[]
    for name in c.BLOCKS:
        for v in (0,1):
            pair=(v,1-v)
            for i,text in enumerate([reference(name,v),swap_gates(reference(name,v)),
                                     c.source(name,0),c.source(name,1),c.source(name,0,3)]):
                verdict=c.check(name,pair,text)
                require(all(bool(n)==(i>=2) for n in verdict['errors']),'Weak intervention')
                out.append(dict(obj=name,v=v,kind=i,source=pin(text),**verdict))
    return out


def intervention(order=True, endpoint=True):
    """Change only descriptions. Keep every starter, answer and shuffled index."""
    fit=coupled.training()[0]
    for rows in fit.values():
        for i,r in enumerate(rows):
            src,rest=r['prompt'].split('endmodule\n')
            lines=rest.removesuffix(instruction()).splitlines()
            require(len(lines)==2,'Incorrect training clauses')
            for bit,line in enumerate(lines):
                old,n=line.rsplit('First excluded slot after the window: ',1)
                end=int(n[:-1])
                name=old.split(':')[0]
                require(re.search(r'assign '+name+r' = [^;]*<= '+str(end-1)+';',r['answer']),
                        'Changed inclusive endpoint')
                if endpoint and i & (8<<bit):
                    lines[bit]=old+'Last included slot: '+str(end-1)+'.'
            if order and i&4:
                lines.reverse()
            r['prompt']=src+'endmodule\n'+'\n'.join(lines)+instruction()
    return fit


def grade(rows):
    answers=[]
    for t,y in zip(data()['test'],rows,strict=True):
        require(y['id']==t['id'],'Wrong prompt')
        tag,name,v=y['id'].split('/')
        v=int(v)
        text=y['text'].strip()
        result=c.check(name,(v,1-v),text)
        if 'errors' in result:
            result['switched']=all(c.trace(text,k)==c.expected(name,(1-v,v),k) for k in (54459,4145))
        answers.append(dict(id=t['id'],source=pin(text),**result))
    return dict(rows=answers)


def analysis(runs,get,validate,name):
    from .review import model
    original=name=='reorder'
    require(name in ('reorder','permute','endpoint','vary'),'Unknown intervention')
    train=coupled.training()[0] if original else intervention(name!='endpoint',name!='permute')
    parents={r['run'].replace('coupled',name):r['result'] for r in get('coupled.ndjson.gz')}
    require(len(runs)==4 and {r['run'] for r in runs}==set(parents),'Missing arm')
    if validate:
        require(controls()==get('reorder-control.ndjson.gz')[0],'Weak controls')
    by={}
    for r in runs:
        key=r['run']
        trainfile='coupled-fit.json' if original else name+'-fit.json'
        x=model(r,{trainfile:train,'reorder-test.json':data()},'module_fit')
        cfg=x['plan']
        require(x['weights']==parents[key]['weights'] and cfg['max_tokens']==cfg['short_tokens']==1280,
                'Model mismatch')
        if original:
            require(cfg['adapter']==parents[key]['adapter'] and not x['steps'],'Wrong adapter')
        else:
            require('start' not in cfg and all(cfg[k]==parents[key]['plan'][k] for k in
                    ('arm','seed','size','lr')),'Intervention drift')
        if validate:
            require(grade(x['rows'])==r['grade'],'Different scores')
        grouped={}
        for t,g,y in zip(data()['test'],r['grade']['rows'],x['rows'],strict=True):
            require(g['id']==y['id']==t['id'] and g['source']==pin(y['text'].strip()),'Wrong answer')
            tag,obj,_=t['id'].split('/')
            ok=g['category']=='pass'
            count=by.setdefault(key,{}).setdefault(tag,Counter())
            count.update(n=1,success=ok,switched=g.get('switched',False),length=y['stop']=='length')
            grouped.setdefault((tag,obj),[]).append(ok)
        for (tag,obj),flags in grouped.items():
            by[key][tag]['paired']+=int(all(flags))
    return by


if __name__=='__main__':
    dest=Path(sys.argv[1])
    if len(sys.argv)>2:
        write(dest/'reorder-check.json',controls())
        write(dest/'reorder-test.json',data())
    else:
        result=grade(read(dest/'result.json')['rows'])
        print(dest.name,Counter(r['id'].split('/')[0] for r in result['rows'] if r['category']=='pass'))
        write(dest/'grade.json',result)
