"""A context length intervention, with the faulty line, rule and target held fixed."""
from collections import Counter
from pathlib import Path
import sys
from . import replication,gating
from .systems import targets,check,statement
from .judge import allowed
from research.phase_vi.assets import pin,require
from research.phase_vi.pipeline import read,write


def data(parents):
    base=gating.train(parents)['exposure']
    files=[c.source(l[0]) for _,c,g,l in replication.systems()]
    long=[]
    for row in base:
        hint,rest=row['prompt'].split('\n',1)
        unrelated=files[row['group']%len(files)]
        require(row['answer'] not in unrelated,'Outcome exposure')
        long.append(dict(row,prompt=hint+'\nOther design for context:\n'+unrelated+
                         '\nFaulty assignment:\n'+rest))
    test=[]
    for row in gating.exercise()['test']:
        text=row['prompt']
        if row['mode']=='slice':
            test.append(row)
            continue
        split=text.index('module target')
        head=text[:split].rstrip()
        src,instruction=text[split:].rsplit('\n',1)
        require(pin(src)==row['init'],'Source split')
        line=statement(src,gating.SITES[row['object']][0])
        test.append(row)
        for suffix,msg in [('_end',src+'\n'+head+'\n'+instruction),
                           ('_focus',src+'\n'+head+'\n'+line+'\n'+instruction)]:
            test.append(dict(row,id=row['id']+suffix,mode=row['mode']+suffix,prompt=msg))
    duplicates={}
    for t in test:
        duplicates.setdefault(t['prompt'],[]).append(t['id'])
    require(len(test)==168 and sorted(sorted(v) for v in duplicates.values() if len(v)>1)==
            [[f'lin_service/{d}/slice',f'spmi/{d}/slice'] for d in ('invert','unguarded')],
            'Changed prompt overlap')
    return dict(context=long),dict(test=test)


def grade(parents,outputs):
    test=data(parents)[1]['test']
    sources={c.family:(g,c.source(l[0])) for _,c,g,l in targets()}
    cache={}
    rows=[]
    for t,y in zip(test,outputs,strict=True):
        require(t['id']==y['id'],'Detached answer')
        obj=t['object']
        dst=gating.SITES[obj][0]
        g,src=sources[obj]
        line=y['text'].strip()
        result=dict(id=t['id'],passed=False,category='format')
        if allowed(line,dst,src):
            body=src.replace(statement(src,dst),line)
            key=pin(body)
            if key not in cache:
                cache[key]=[check(g,body,k) for k in ('terminal','heldout')]
            a,b=cache[key]
            result.update(sha=key,unchanged=key==t['init'],passed=a['reward']==b['reward']==1,
                          category=a['category'] if a['category']==b['category'] else 'disagreement',
                          scores=[a['reward'],b['reward']])
        rows.append(result)
    return dict(rows=rows)


def analysis(runs,parents,previous,validate):
    from .review import model
    train,test=data(parents)
    history={r['run']:r for r in previous}
    by={}
    for run in runs:
        x=model(run,{'context-fit.json':train,'context-test.json':test},'sft')
        cfg=x['plan']
        prefix=f"mask-{cfg['seed']}-exposure"
        earlier=history[prefix]
        require(x['weights']==earlier['result']['weights'] and cfg['size']=='15' and
                cfg['max_tokens']==64 and cfg['lr']==5e-5,'Comparison drift')
        repeated=cfg['arm']=='base'
        if repeated:
            require(x['steps']==0 and cfg['adapter']==earlier['result']['adapter'],'Not frozen')
        else:
            require('start' not in cfg and x['steps']==192 and x['labels']==earlier['result']['labels'],
                    'Training changed')
        if validate:
            require(grade(parents,x['rows'])==run['grade'],'Grade drift')
        old={r['id']:r for r in earlier['result']['rows']}
        stats={}
        for t,y,g in zip(test['test'],x['rows'],run['grade']['rows'],strict=True):
            require(t['id']==g['id']==y['id'],'Unmatched output')
            k=t['defect']+'/'+t['mode']
            d=stats.setdefault(k,Counter())
            d.update(n=1,passed=g['passed'],unchanged=g.get('unchanged',False))
            if repeated and t['id'] in old:
                d.update(identical=old[t['id']]['text']==y['text'])
        by[run['run']]=stats
    require(len(runs)==len(by)==4,'Lost fit')
    return by


if __name__=='__main__':
    path=Path(sys.argv[1])
    if len(sys.argv)>2:
        train,test=data(read(path/'mined.json')['parents'])
        write(path/'context-fit.json',train)
        write(path/'context-test.json',test)
    else:
        r=grade(read(path.parent/'mined.json')['parents'],read(path/'result.json')['rows'])
        write(path/'grade.json',r)
        print(path.name,Counter(v['id'].split('/')[-1] for v in r['rows'] if v['passed']))
