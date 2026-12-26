"""Complete a policy block on sibling system contracts, recomputing the public witness."""
from collections import Counter
from difflib import SequenceMatcher
from importlib import import_module
import os
from pathlib import Path
import re
import sys
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import write,read
from . import systems,replication,probes


def split(x,y):
    a,b=x.splitlines(),y.splitlines()
    edits=[s for s in SequenceMatcher(None,a,b,autojunk=False).get_opcodes() if s[0]!='equal']
    if len(edits)!=1:
        return
    kind,i,j,k,l=edits[0]
    if kind!='replace' or max(j-i,l-k)>2:
        return
    hole='/* MISSING */'
    template='\n'.join(a[:i]+[hole]+a[j:])
    opts=['\n'.join(lines).strip() for lines in (a[i:j],b[k:l])]
    require(template.count(hole)==1 and opts[0]!=opts[1],'Non-unique edit')
    return template,opts


def objects():
    for part,collection in [('fit',replication.systems),('test',systems.targets)]:
        for family,first,_,legal in collection():
            siblings=[c for c in import_module('task_families.'+family+'.design').objects()
                      if c.family==first.family and not c.observer]
            yield part,family,first.family,siblings,legal[0]


def verifier(family,c):
    cls=import_module('task_families.'+family+'.verify').Grade
    return cls(c,Path(os.environ.get('IV','.')))


def qualify():
    result=[]
    skipped=[]
    for part,family,obj,siblings,key in objects():
        accepted=0
        for i,a in enumerate(siblings):
            if accepted==(3 if part=='fit' else 1):
                break
            for b in siblings[i+1:]:
                dual=split(a.source(key),b.source(key))
                if not dual:
                    continue
                require(a.inputs==b.inputs and a.outputs==b.outputs,'Mismatched ports')
                scaffold,options=dual
                variants=[scaffold.replace('/* MISSING */',s) for s in options]
                rows=[]
                for truth,c in enumerate([a,b]):
                    g=verifier(family,c)
                    stimulus=g.steps.material(c,'public')[1].splitlines()
                    measurements=[probes.observe(c,src,stimulus)[0] for src in variants]
                    width=sum(w for w,name in c.outputs)
                    require(measurements[truth]==[r[-width:] for r in stimulus],'Public mismatch')
                    first=next(((t,j) for t,(u,v) in enumerate(zip(*measurements,strict=True))
                                for j,(p,q) in enumerate(zip(u,v,strict=True)) if {p,q}=={'0','1'}),None)
                    if first is None:
                        break
                    t,j=first
                    scores=[[systems.check(g,src,k) for k in ('terminal','heldout')] for src in variants]
                    if not all(r['category']=='transition_mismatch' for r in scores[1-truth]):
                        skipped.append(dict(object=obj,contracts=[a.name,b.name],scores=scores))
                        break
                    require(all(r['reward']==1 for r in scores[truth]),'Reference failed')
                    rows.append(dict(grid=pin(str(stimulus)),edge=t,bit=width-j-1,scores=scores,
                                     predicted=[u[t][j] for u in measurements],actual=stimulus[t][-width+j]))
                if len(rows)==2:
                    result.append(dict(group=family,part=part,object=obj,names=[a.name,b.name],
                                       scaffold=pin(scaffold),labels=list(map(pin,options)),checks=rows))
                    accepted+=1
                    break
        if not accepted:
            skipped.append(dict(object=obj,reason='no eligible single block'))
    return dict(admitted=result,not_used=skipped)


def contexts(control):
    catalog={o:(fam,vs,k) for _,fam,o,vs,k in objects()}
    for pair in control['admitted']:
        family,vs,k=catalog[pair['object']]
        x,y=[next(c for c in vs if c.name==name) for name in pair['names']]
        template,labels=split(x.source(k),y.source(k))
        require(pin(template)==pair['scaffold'] and list(map(pin,labels))==pair['labels'],'Stale scaffold')
        for truth,c in enumerate([x,y]):
            yield pair,c,truth,template,labels,verifier(family,c)


def message(c,scaffold,options,obs,mode,reverse):
    spec=c.spec().split('Submit ')[0].split('module target')[0].strip()
    if mode=='meter':
        spec='Infer the missing policy from public measurements.'
    prefix=(spec+'\n'+scaffold+'\nReplace /* MISSING */. Output only the missing Verilog statements. '
            'No Markdown or explanation.')
    if mode=='free':
        return prefix
    text=prefix+'\nTwo possible replacements, with their predictions on the same public run:'
    for j,i in enumerate((0,1)[::1-2*reverse]):
        text+=f"\nOption {j+1}: {options[i]}\nPredicted value: {obs['predicted'][i]}."
    v='?' if mode=='library' else obs['actual']
    return text+f"\nCycle {obs['edge']}, output bit {obs['bit']}. Measured value: {v}. Return the code."


def data(control):
    train={'hidden':[],'measured':[]}
    test=[]
    for pair,c,t,src,options,g in contexts(control):
        obs=pair['checks'][t]
        a,b=pair['checks']
        require(all(a[k]==b[k] for k in ('edge','bit','predicted')) and a['actual']!=b['actual'],
                'Probe identity changed with the contract')
        require(obs['predicted'][t]==obs['actual']!=obs['predicted'][1-t],'Wrong measurement')
        for mode in ['free','library','evidence','meter']:
            for rev in range(1 if mode=='free' else 2):
                msg=message(c,src,options,obs,mode,rev)
                if pair['part']=='fit':
                    if mode in ('library','evidence'):
                        arm='hidden' if mode=='library' else 'measured'
                        train[arm].append(dict(prompt=msg,answer=options[t],group=pair['object']))
                else:
                    test.append(dict(id=f"{c.name}/{mode}/{rev}",object=pair['object'],group=pair['group'],
                                     mode=mode,order=rev,prompt=msg))
    require(len({r['id'] for r in test})==len(test),'Nonunique test')
    for arm,v in train.items():
        require(len({r['prompt'] for r in v})==len(v),'Repeated teaching prompt')
        require(not {r['answer'] for r in v}.intersection(
            s for p,c,t,_,opts,g in contexts(control) if p['part']=='test' for s in opts),'Shared label')
    return train,dict(test=test)


def grade_v1(control,outputs):
    tests=data(control)[1]['test']
    env={c.name:(t,src,opts,g) for p,c,t,src,opts,g in contexts(control) if p['part']=='test'}
    cache={}
    rows=[]
    for test,y in zip(tests,outputs,strict=True):
        require(y['id']==test['id'],'Wrong response')
        name=y['id'].split('/')[0]
        truth,src,options,g=env[name]
        text=y['text'].strip()
        row=dict(id=y['id'],passed=False,category='invalid',target=text==options[truth],
                 opposite=text==options[1-truth],sha=pin(text))
        if (0<len(text)<=512 and text.isascii() and
                re.fullmatch(r"[A-Za-z0-9' \n\t\[\]{}:;()<>!^?=~&|,+*-]+",text)
                and not re.search(r'\b(module|endmodule|generate|initial|always|while|for|forever)\b',text)):
            if (name,text) not in cache:
                cache[name,text]=[systems.check(g,src.replace('/* MISSING */',text),role)
                                 for role in ('terminal','heldout')]
            a,b=cache[name,text]
            row.update(category=a['category'] if a['category']==b['category'] else 'disagreement',
                       passed=a['reward']==b['reward']==1,scores=[a['reward'],b['reward']])
        rows.append(row)
    return dict(rows=rows)


def grade(control,outputs):
    # Keep historical preflight reachable only through an explicit legacy call.
    from .policy_v2 import rescore
    return rescore(control,outputs)


if __name__=='__main__':
    folder=Path(sys.argv[1])
    if len(sys.argv)>2:
        control=qualify()
        train,test=data(control)
        write(folder/'block-check.json',control)
        write(folder/'block-fit.json',train)
        write(folder/'block-test.json',test)
        print(len(train['hidden']),len(test['test']),Counter(r['object'] for r in control['admitted']))
        print([s['object'] for s in control['not_used']])
    else:
        results=grade(read(folder.parent/'block-check.json'),read(folder/'result.json')['rows'])
        write(folder/'grade.json',results)
        print(folder.name,Counter(r['id'].split('/')[1] for r in results['rows'] if r['passed']))
