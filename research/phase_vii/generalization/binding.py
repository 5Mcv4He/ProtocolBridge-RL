"""Force opposite answers under a one-bit change of measurement during training."""
from pathlib import Path
from collections import Counter
import sys
from research.phase_vi.pipeline import read,write
from research.phase_vi.assets import require,pin
from . import contracts,policy_v2,follow


def data(control):
    original,public=contracts.data(control)
    train={'masked':[],'compact':[]}
    added=[]
    for pair,c,t,src,options,g in contracts.contexts(control):
        for rev in [0,1]:
            for mode in train:
                prompt=contracts.message(c,src if mode=='masked' else
                                         'Block '+pin(src)[:8]+' /* MISSING */',options,
                                         pair['checks'][t],'meter',rev)
                if pair['part']=='fit':
                    train[mode].append(dict(prompt=prompt,answer=options[t],group=pair['object']))
                elif mode=='compact':
                    added.append(dict(id=f'{c.name}/compact/{rev}',mode='compact',object=pair['object'],
                                      group=pair['group'],order=rev,prompt=prompt))
    for rows in train.values():
        require(len({r['prompt'] for r in rows})==96,'Repeated training prompt')
        require([r['answer'] for r in rows]==[r['answer'] for r in original['measured']],'Label drift')
        for i in range(len(rows)):
            a,b=rows[i],rows[i^2]
            require(a['answer']!=b['answer'] and len(a['prompt'])==len(b['prompt']) and
                    sum(x!=y for x,y in zip(a['prompt'],b['prompt']))==1,'Uncontrolled pair')
    return train,dict(test=public['test']+added)


def grade(control,rows):
    tests=data(control)[1]['test']
    require([r['id'] for r in rows]==[t['id'] for t in tests],'Wrong panel')
    extra={r['id'].replace('/compact/','/meter/'):r['text'] for r in rows[140:]}
    fixed=policy_v2.rescore(control,rows[:140])['rows']
    # Keep the original verifier and identity rules for compact reports.
    second=policy_v2.rescore(control,[dict(id=r['id'],text=extra.get(r['id'],'')) for r in rows[:140]])['rows']
    fixed.extend(dict(r,id=r['id'].replace('/meter/','/compact/')) for r in second if r['id'] in extra)
    require([r['id'] for r in fixed]==[r['id'] for r in rows],'Wrong splice')
    return dict(rows=fixed)


def analysis(runs,control,baseline,validate):
    from .review import model
    train,test=data(control)
    names={f'bind-{s}-{a}' for s in (712,942) for a in train}
    require(len(runs)==4 and {r['run'] for r in runs}==names,'Missing bind jobs')
    out={}
    for r in runs:
        x=model(r,{'bind-fit.json':train,'bind-test.json':test},'sft')
        c=x['plan']
        prior=next(v for v in baseline if v['run']==f"block-{c['seed']}-measured")['result']
        require(c['size']=='15' and c['lr']==5e-5 and c['max_tokens']==112 and
                f"bind-{c['seed']}-{c['arm']}"==r['run'] and x['weights']==prior['weights'] and
                x['labels']==prior['labels'] and 'adapter' not in c,'Unmatched treatment')
        if validate:
            require(grade(control,x['rows'])==r['grade'],'Grade drift')
        out[r['run']]=follow.per_mode(test['test'],r)
    return out


if __name__=='__main__':
    d=Path(sys.argv[1])
    if len(sys.argv)>2:
        train,test=data(read(d/'block-check.json'))
        write(d/'bind-fit.json',train)
        write(d/'bind-test.json',test)
        print([len({x['prompt'] for x in group}) for group in [*train.values(),test['test']]])
    else:
        scores=grade(read(d.parent/'block-check.json'),read(d/'result.json')['rows'])
        write(d/'grade.json',scores)
        print(d.name,Counter(x['id'].split('/')[-2] for x in scores['rows'] if x['passed']))
