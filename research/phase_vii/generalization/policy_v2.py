"""Versioned correction of the H16 submission wrapper. Never rewrite original scores."""
from collections import Counter
from pathlib import Path
import re
import sys
import json,gzip
from . import systems,contracts
from .holdout import REPORT
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import write,read
from ..archive import save


def admitted(text):
    return bool(0<len(text)<=512 and text.isascii() and
        re.fullmatch(r"[A-Za-z0-9_' \n\t\[\]{}:;()<>!^?=~&|,+*-]+",text) and
        not re.search(r'\b(module|endmodule|generate|initial|always|while|for|forever)\b',text))


def rescore(control,answers):
    tests=contracts.data(control)[1]['test']
    env={c.name:(t,src,opts,g) for p,c,t,src,opts,g in contracts.contexts(control) if p['part']=='test'}
    results=[]
    cache={}
    for t,y in zip(tests,answers,strict=True):
        require(t['id']==y['id'],'Out of order')
        key=t['id'].split('/')[0]
        truth,src,labels,grader=env[key]
        text=y['text'].strip()
        record=dict(id=y['id'],passed=False,category='invalid',target=text==labels[truth],
                    opposite=text==labels[1-truth],sha=pin(text))
        if admitted(text):
            if (key,text) not in cache:
                full=src.replace('/* MISSING */',text)
                cache[key,text]=[systems.check(grader,full,role) for role in ('terminal','heldout')]
            a,b=cache[key,text]
            record.update(category=a['category'] if a['category']==b['category'] else 'disagreement',
                    passed=a['reward']==b['reward']==1,scores=[a['reward'],b['reward']])
        require(not record['target'] or record['passed'],'Still rejecting reference')
        require(not record['opposite'] or record['category']=='transition_mismatch','Uninformative mismatch')
        results.append(record)
    return dict(rows=results)


def gate(control):
    labels={c.name:(t,opts) for p,c,t,src,opts,g in contracts.contexts(control) if p['part']=='test'}
    tests=contracts.data(control)[1]['test']
    results=[]
    for wrong in (False,True):
        answers=[]
        for row in tests:
            t,opts=labels[row['id'].split('/')[0]]
            answers.append(dict(id=row['id'],text=opts[t^wrong]))
        old=contracts.grade_v1(control,answers)['rows']
        new=rescore(control,answers)['rows']
        require(all(r['passed']!=wrong and r['scores']==[int(not wrong)]*2 for r in new),
                'Incomplete wrapper control')
        results.append(dict(wrong=wrong,n=len(new),unique=len(labels),
            old=dict(Counter(x['category'] for x in old)),new=dict(Counter(x['category'] for x in new))))
    return results


def audit(original,revised,control,validation):
    if validation:
        require(gate(control)==revised['gate'],'Wrapper controls changed')
    corrected=[]
    delta={}
    for a,b in zip(original,revised['runs'],strict=True):
        require(a['run']==b['run'],'Lost binding')
        if validation:
            require(rescore(control,a['result']['rows'])==b['grade'],'Block regrade drift')
        stats=Counter()
        for x,y,z in zip(a['result']['rows'],a['grade']['rows'],b['grade']['rows'],strict=True):
            require(x['id']==y['id']==z['id'] and y['sha']==z['sha']==pin(x['text'].strip()),'Artifact changed')
            if y!=z:
                require(y['category']=='invalid' and '_' in x['text'] and admitted(x['text']),
                        'Unexpected change in scope')
            stats.update(n=1,old=y['passed'],current=z['passed'],changed=y!=z,
                         rescued=not y['passed'] and z['passed'],literal=z['target'])
        corrected.append(dict(a,grade=b['grade']))
        delta[a['run']]=dict(stats)
    return corrected,delta


if __name__=='__main__':
    if len(sys.argv)>1:
        path=Path(sys.argv[1])
        result=gate(read(path/'block-check.json'))
        write(path/'surface-check.json',result)
        print(result)
    else:
        original=list(map(json.loads,gzip.open(REPORT/'block.ndjson.gz')))
        data,=map(json.loads,gzip.open(REPORT/'block-control.ndjson.gz'))
        updated=dict(gate=gate(data),runs=[dict(run=a['run'],grade=rescore(data,a['result']['rows']))
                                            for a in original])
        _,stats=audit(original,updated,data,False)
        save(REPORT/'block-v2.ndjson.gz',[updated])
        print(stats)
