"""Whole-system production, retaining independent generators across fitting and testing."""
from collections import Counter
from pathlib import Path
import sys
import re
from . import contracts,systems
from research.phase_vi.assets import pin,require
from research.phase_vi.pipeline import read,write


def hint(src,role):
    if role=='bare':
        return ''
    if role=='declarations':
        # Only internal declaration lines, without any initializers.
        decl=[x.strip() for x in src.splitlines() if
              re.fullmatch(r'\s*(logic|reg|wire)\s+(\[\d+:\d+\]\s*)?[\w, ]+;\s*',x)]
        require(bool(decl),'Missing architecture')
        return '\nOptional internal declarations:\n'+'\n'.join(decl)
    require(role=='frame','Bad role')
    partial,count=re.subn(r'(?m)^assign (\w+) = [^;]+;',r'// supply assignment for \1',src)
    require(count>=2 and 'assign ' not in partial,'Incomplete elision')
    return '\nPartial implementation missing all continuous assignments:\n'+partial


def prompt(c,src,role):
    text=c.spec()
    if 'module target' not in text:
        text+='\nRequired header:\n'+src.split(';',1)[0]+';'
    return text+hint(src,role)+'\nReturn a complete SystemVerilog module without Markdown or explanation.'


def labels():
    for part,group,obj,items,key in contracts.objects():
        for c in items if part=='fit' else items[:1]:
            yield part,group,obj,c,c.source(key)


def data():
    train={'bare':[],'frame':[]}
    test=[]
    for part,group,obj,c,src in labels():
        if part=='fit':
            for role,rows in train.items():
                rows.append(dict(group=group,object=obj,contract=c.name,
                                 prompt=prompt(c,src,role),answer=src.strip()))
        else:
            for role in ('bare','declarations','frame'):
                test.append(dict(id=c.name+'/'+role,mode=role,group=group,object=obj,
                                 prompt=prompt(c,src,role)))
    for rows in train.values():
        require(len({r['prompt'] for r in rows})==len(rows),'Ambiguous contract')
        for k in ('object','group','prompt'):
            require({r[k] for r in rows}.isdisjoint(t[k] for t in test),'Overlap '+k)
    require(len({t['prompt'] for t in test})==len(test)==36,'Panel drift')
    return train,dict(test=test)


def controls():
    rows=[]
    for part,group,obj,c,src in labels():
        g=contracts.verifier(group,c)
        good=[systems.check(g,src.strip(),k) for k in ('terminal','heldout')]
        require(all(x['reward']==1 for x in good),'Broken label '+c.name)
        # The zero-forcing fault is admitted only if observable on both stimuli.
        bad=None
        for stmt in re.finditer(r'(?m)^assign (\w+) = [^;]+;',src):
            changed=src[:stmt.start()]+'assign '+stmt[1]+' = 0;'+src[stmt.end():]
            scores=[systems.check(g,changed,k) for k in ('terminal','heldout')]
            if all(x['category']=='transition_mismatch' and x['reward']==0 for x in scores):
                bad=dict(signal=stmt[1],scores=scores)
                break
        require(bad is not None,'No observable mutant '+c.name)
        rows.append(dict(contract=c.name,group=group,part=part,object=obj,good=good,bad=bad))
    return rows


def grade(outputs):
    tests=data()[1]['test']
    env={obj:contracts.verifier(group,c) for part,group,obj,c,_ in labels() if part=='test'}
    results=[]
    for t,y in zip(tests,outputs,strict=True):
        require(t['id']==y['id'],'Wrong delivery')
        src=y['text'].strip()
        g=env[t['object']]
        a,b=[systems.check(g,src,k) for k in ('terminal','heldout')]
        results.append(dict(id=t['id'],sha=pin(src),passed=a['reward']==b['reward']==1,
            category=a['category'] if a['category']==b['category'] else 'disagreement',
            scores=[a['reward'],b['reward']]))
    return dict(rows=results)


if __name__=='__main__':
    folder=Path(sys.argv[1])
    if len(sys.argv)>2:
        train,test=data()
        check=controls()
        write(folder/'assembly-check.json',check)
        write(folder/'assembly-fit.json',train)
        write(folder/'assembly-test.json',test)
        print(len(train['bare']),len(test['test']),len(check))
    else:
        result=grade(read(folder/'result.json')['rows'])
        write(folder/'grade.json',result)
        print(folder.name,Counter((x['id'].split('/')[-1],x['category']) for x in result['rows']))
