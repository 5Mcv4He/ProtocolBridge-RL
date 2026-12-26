"""Separate full-file reproduction from generating a complete combinational path."""
from collections import Counter
from pathlib import Path
import sys
import re
from . import assembly,contracts,rebuild,systems,judge
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import read,write

ASSIGN=re.compile(r'^assign (\w+) = [^;]+;',re.M)


def insert(src,ports,answer):
    """Replace exactly the specified continuous assignments, once and in order."""
    if len(answer)>6000 or not answer.isascii():
        return
    parts=answer.strip().split(';')
    if len(parts)!=len(ports)+1 or parts[-1]:
        return
    for name,text in zip(ports,parts[:-1]):
        line=text.strip()+';'
        # Admit bounded concatenation without expanding the older one-line grammar.
        if not re.fullmatch(r"[\w\s\[\]():?!&|~<>=',{}^+;-]+",line):
            return
        if '{' in line or '}' in line:
            if line.count('{')!=line.count('}') or line.count('{')>5:
                return
            if any(int(v)>16 for v in re.findall(r'([0-9]+)\s*\{',line)):
                return
        if not judge.allowed(re.sub(r'[{},]',' ',line),name,src):
            return
        src=src.replace(systems.statement(src,name),line)
    return src


def rows(panel):
    for case,(part,group,obj,c,src) in zip(panel,assembly.labels(),strict=True):
        require(case['id']==c.name and case['valid'][0]['source']==pin(src.strip()),'Identity drift')
        all_ports=[m[1] for m in ASSIGN.finditer(src)]
        variants=dict(rebuild.variants(obj,src,part=='fit'))
        for role in [*case['bad'],*(['notes'] if part=='test' else []),'all']:
            fault=role if role in case['bad'] else ('2' if part=='test' else next(iter(case['bad'])))
            mask=case['bad'][fault]['mask']
            negative=variants[tuple(mask)]
            ports=[d for d in all_ports if role=='all' or
                   systems.statement(src,d)!=systems.statement(negative,d)]
            require(len(ports)==(len(all_ports) if role=='all' else 2 if role=='notes' else int(role)),
                    'Bad projection')
            hint=''
            if role=='notes':
                hint='\nNotes:\n'+'\n'.join(x[0]+': '+x[3] for x in systems.TARGETS[obj])
            context=src
            for d in ports:
                context=context.replace(systems.statement(src,d),'// supply assignment for '+d)
            msg=(c.spec()+'\nPartial implementation:\n'+context+hint+
                 '\nReturn only the missing continuous assign statements, in this order: '+
                 ', '.join(ports)+'. No module wrapper, comments or Markdown.')
            item=dict(id=c.name+'/'+role,group=group,object=obj,prompt=msg,ports=ports,mode=role)
            yield part,item,c,src,negative


def extract(src,ports):
    return '\n'.join(systems.statement(src,p) for p in ports)


def data(panel):
    train=[]
    tests=[]
    for part,item,c,src,bad in rows(panel):
        if part=='fit':
            train.append(dict(item,answer=extract(src,item['ports'])))
        else:
            tests.append(item)
    require(len(train)==80 and len(tests)==48 and len({r['prompt'] for r in train+tests})==128,'Bad panel')
    return dict(holes=train),dict(test=tests)


def controls(panel):
    out=[]
    for _,item,c,src,bad in rows(panel):
        ports=item['ports']
        g=contracts.verifier(item['group'],c)
        for ok,raw in [(True,src),(False,bad)]:
            x=insert(src,ports,extract(raw,ports))
            require(x==raw,'Malformed wrapper '+item['id'])
            check=rebuild.checks(g,x)
            require(all(v['reward']==int(ok) and (ok or v['category']=='transition_mismatch')
                        for v in check),'Weak control')
            out.append(dict(id=item['id'],legal=ok,scores=check))
    return out


def grade(panel,answers):
    tests=[r for r in rows(panel) if r[0]=='test']
    out=[]
    for (_,t,c,src,_),y in zip(tests,answers,strict=True):
        require(y['id']==t['id'],'Changed order')
        text=y['text']
        candidate=insert(src,t['ports'],text)
        record=dict(id=t['id'],passed=False,sha=pin(text),category='invalid_patch')
        if candidate:
            g=contracts.verifier(t['group'],c)
            a,b=rebuild.diagnostic(g,candidate)
            scores=[a['reward'],b['reward']]
            record.update(passed=scores==[1,1],scores=scores,source=pin(candidate),
                category=a['category'] if a['category']==b['category'] else 'disagreement')
        out.append(record)
    return dict(rows=out)


def analysis(runs,panel,record,validate):
    from .review import model
    train,test=data(panel)
    if validate:
        require(controls(panel)==record,'Control drift')
    require(len(runs)==3 and {r['run'] for r in runs}=={'holes-base','holes-712','holes-942'},'Schedule drift')
    results={}
    for run in runs:
        x=model(run,{'holes-fit.json':train,'holes-test.json':test},'sft')
        cfg=x['plan']
        require(cfg['size']=='15' and cfg['lr']==5e-5 and cfg['max_tokens']==512 and
                cfg['arm']==('base' if run['run']=='holes-base' else 'holes')
                and cfg['seed']==(942 if run['run'].endswith('942') else 712) and 'adapter' not in cfg,
                'Training condition drift')
        if validate:
            require(grade(panel,x['rows'])==run['grade'],'Grade drift')
        by={}
        for t,y,r in zip(test['test'],x['rows'],run['grade']['rows'],strict=True):
            require(t['id']==y['id']==r['id'] and r['sha']==pin(y['text']),'Wrong output')
            stat=by.setdefault(t['mode'],Counter())
            stat.update(n=1,success=r['passed'],interrupted=y['stop']!='stop')
            stat['grade_'+r['category']]+=1
        results[run['run']]=by
    return results


if __name__=='__main__':
    d=Path(sys.argv[1])
    panel=read((d if len(sys.argv)>2 else d.parent)/'rebuild-check.json')
    if len(sys.argv)>2:
        train,test=data(panel)
        check=controls(panel)
        write(d/'holes-check.json',check)
        write(d/'holes-fit.json',train)
        write(d/'holes-test.json',test)
        print(len(check))
    else:
        result=grade(panel,read(d/'result.json')['rows'])
        write(d/'grade.json',result)
        print(d.name,Counter(r['category'] for r in result['rows']))
