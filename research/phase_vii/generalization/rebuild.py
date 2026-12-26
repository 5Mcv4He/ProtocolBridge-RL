"""Full-file repair. Preserve all model edits, including unrelated regressions."""
from collections import Counter
from itertools import product
from pathlib import Path
import re
import sys
from . import systems as s,assembly,replication,contracts
from research.phase_vi.pipeline import read,write
from research.phase_vi.assets import require,pin


def variants(obj,src,fit):
    sites=(replication.SITES if fit else s.TARGETS)[obj]
    for pattern in product(range(3),repeat=2):
        if pattern==(0,0):
            continue
        candidate=src
        for i,(signal,first,last,note) in zip(pattern,sites):
            if not i:
                continue
            line=s.statement(src,signal)
            if line.split(' = ',1)[1].count((first,last)[i-1])!=1:
                break
            candidate=candidate.replace(line,s.invert(line,(first,last)[i-1]))
        else:
            yield pattern,candidate


def checks(g,src):
    return [s.check(g,src,k) for k in ('terminal','heldout')]


def diagnostic(g,src):
    try:
        return checks(g,src)
    except ValueError as exc:
        if str(exc)!='Inconclusive simulation':
            raise
        return [dict(category='inconclusive',reward=None) for _ in range(2)]


def controls():
    report=[]
    for i,(part,group,obj,c,src) in enumerate(assembly.labels()):
        fit=part=='fit'
        g=contracts.verifier(group,c)
        good=checks(g,src.strip())
        require(all(r['reward']==1 for r in good),'Bad starting reference')
        variants_by_count={}
        for n in ([1+i%2] if fit else [1,2]):
            choices=[(x,y) for x,y in variants(obj,src,fit) if sum(j!=0 for j in x)==n]
            start=i%len(choices) if choices else 0
            for mask,changed in choices[start:]+choices[:start]:
                scores=checks(g,changed.strip())
                if all(r['category']=='transition_mismatch' and r['reward']==0 for r in scores):
                    variants_by_count[str(n)]=dict(mask=list(mask),scores=scores)
                    break
            require(str(n) in variants_by_count,'No observable fault '+c.name+' '+str(n))
        report.append(dict(id=c.name,valid=good,bad=variants_by_count))
    return report


def message(c,src,note):
    return (c.spec()+'\nReview this implementation. Up to two assignments may have an operand '
        'with incorrect polarity. Repair all such errors. Otherwise preserve the module unchanged. '
        'Return the complete module, without Markdown.\n'+src.strip()+note)


def dataset(control):
    train={'copy':[],'repair':[]}
    test=[]
    sources={}
    for item,(part,group,obj,c,src) in zip(control,assembly.labels(),strict=True):
        require(c.name==item['id'] and item['valid'][0]['source']==pin(src.strip()),'Wrong contract')
        faults=dict(variants(obj,src,part=='fit'))
        cases={}
        for k,v in item['bad'].items():
            draft=faults[tuple(v['mask'])]
            require(all(r['source']==pin(draft.strip()) for r in v['scores']),'Stale start')
            cases[k]=draft
        if part=='fit':
            for arm in train:
                initial=src if arm=='copy' else next(iter(cases.values()))
                train[arm].append(dict(prompt=message(c,initial,''),answer=src.strip(),object=obj))
        else:
            notes='\nReview notes:\n'+'\n'.join(x[0]+': '+x[3] for x in s.TARGETS[obj])
            for role,draft in [('clean',src),('one',cases['1']),('two',cases['2']),('notes',cases['2'])]:
                key=c.name+'/'+role
                sources[key]=(contracts.verifier(group,c),src.strip(),draft.strip())
                test.append(dict(id=key,object=obj,group=group,mode=role,
                    prompt=message(c,draft,notes if role=='notes' else '')))
    require(len(test)==len({r['prompt'] for r in test})==48,'Repeated test')
    require([x['answer'] for x in train['copy']]==[x['answer'] for x in train['repair']]
            ==[x['answer'] for x in assembly.data()[0]['bare']],'Supervision changed')
    return train,dict(test=test),sources


def flat(src):
    return re.sub(r'\s+','',src)


def grade(control,answers):
    _,test,sources=dataset(control)
    rows=[]
    for t,y in zip(test['test'],answers,strict=True):
        require(t['id']==y['id'],'Wrong module')
        g,correct,initial=sources[t['id']]
        src=y['text'].strip()
        a,b=diagnostic(g,src)
        ok=a['reward']==b['reward']==1
        require(src!=correct or ok,'Reference rejected')
        require(src!=initial or ok==(t['mode']=='clean'),'Input changed grade')
        rows.append(dict(id=t['id'],scores=[a['reward'],b['reward']],sha=pin(src),passed=ok,
                 category=a['category'] if a['category']==b['category'] else 'disagreement',
                 same_text=src==initial,same_flat=flat(src)==flat(initial),restored=src==correct,
                 restored_flat=flat(src)==flat(correct)))
    return dict(rows=rows)


def analysis(runs,control,validate):
    from .review import model,arms
    if validate:
        require(controls()==control,'Changed damage')
    train,test,_=dataset(control)
    require(len(runs)==5 and {r['run'] for r in runs}==arms('rebuild',train),'Cohort drift')
    results={}
    for run in runs:
        x=model(run,{'rebuild-fit.json':train,'rebuild-test.json':test},'module_fit')
        cfg=x['plan']
        require(cfg['size']=='15' and cfg['lr']==5e-5 and cfg['max_tokens']==cfg['short_tokens']==1280
                and 'adapter' not in cfg,'Setting drift')
        if validate:
            require(grade(control,x['rows'])==run['grade'],'Grade drift')
        by={}
        for t,y,r in zip(test['test'],x['rows'],run['grade']['rows'],strict=True):
            require(y['id']==r['id']==t['id'] and pin(y['text'].strip())==r['sha'],'Candidate mismatch')
            stats=by.setdefault(t['mode'],Counter())
            stats.update(n=1,success=r['passed'],copy=r['same_text'],flat_copy=r['same_flat'],
                         restored=r['restored'],flat_restored=r['restored_flat'],generated=y['tokens'])
            stats['grade_'+r['category']]+=1
        results[run['run']]=by
    return results


if __name__=='__main__':
    d=Path(sys.argv[1])
    if len(sys.argv)>2:
        panel=controls()
        train,test,_=dataset(panel)
        write(d/'rebuild-check.json',panel)
        write(d/'rebuild-fit.json',train)
        write(d/'rebuild-test.json',test)
        print(len(panel),len(train['copy']),len(test['test']))
    else:
        results=grade(read(d.parent/'rebuild-check.json'),read(d/'result.json')['rows'])
        write(d/'grade.json',results)
        print(d.name,Counter(r['category'] for r in results['rows']))
