"""Conservative public-only edit proposals for single-clock, mixed procedural writers.

Scope is a narrow RTL idiom. The scanner may abstain. No original IDs, target
versions, expected values, or validation/terminal outcomes guide proposal order.
"""
from collections import Counter
from pathlib import Path
import re
import sys
from . import ownership,driver,systems,contracts,repeat_edges as edge,probes
from .holdout import REPORT
from research.phase_vi.assets import pin,require
from ..archive import save


def edits(src):
    # Refuse ambiguity such as multiple edge blocks or complex preprocessor inputs.
    if any(k in src for k in ('`','/*','//')):
        return
    edge_re=r'\balways(?:_ff)?\s*@\s*\(\s*posedge\s+clk\s*\)\s*begin\b'
    heads=list(re.finditer(edge_re,src))
    if len(heads)!=1:
        return
    i=heads[0].start()
    depth=1
    for hit in re.compile(r'\b(begin|end)\b').finditer(src,heads[0].end()):
        depth+=1 if hit[1]=='begin' else -1
        if depth==0:
            j=hit.end()
            break
    else:
        return
    block=src[i:j]
    lhs=set(re.findall(r'\b(\w+)\s*<=',block))
    combo=set(re.findall(r'\b(\w+)\s*=(?!=)',src[:i]+src[j:]))
    names=sorted(lhs&combo)
    if not names or len(names)>4:
        return
    match='(?:'+'|'.join(names)+')'
    # One redundant reset inside the clocked block, or the reverse in the
    # combinational block. Remove only assignments occupying a complete line.
    for op in ('<=','='):
        stmt=r'(?m)^[ \t]*'+match+r'\s*'+op+r"\s*(?:\d+'[dhb])?0+;[ \t]*\n"
        if op=='<=':
            cand=src[:i]+re.sub(stmt,'',block)+src[j:]
        else:
            cand=re.sub(stmt,'',src[:i])+block+re.sub(stmt,'',src[j:])
        if cand!=src:
            yield 'drop_'+('clock' if op=='<=' else 'comb'),cand
    if src.count('always_comb')!=1:
        return
    # Give the register a new name, and expose its value by default.
    body=block
    decl=[]
    defaults=[]
    for name in names:
        decl_re=r'\b(?:reg|logic)\s*(\[\s*\d+:0\])?\s*(?:\w+\s*,\s*)*'+name+r'\b'
        m=re.search(decl_re,src)
        other='pb_store_'+name
        if not m or other in src:
            return
        decl.append(f"logic {m[1] or ''} {other};")
        defaults.append(f'  {name} = {other};')
        body=re.sub(r'\b'+name+r'\b',other,body)
    cand=(src[:i]+body+src[j:]).replace('always_comb begin','always_comb begin\n'+'\n'.join(defaults))
    a,b=cand.split(';',1)
    yield 'split',a+';\n'+'\n'.join(decl)+b


def choose(src,public):
    history=[]
    for method,proposal in [('keep',src),*edits(src)]:
        tags,status=ownership.tags(proposal)
        ok=status=='accepted' and not driver.ISSUES.intersection(tags)
        outcome=public(proposal) if ok else 'not_run'
        history.append(dict(method=method,source=pin(proposal),status=status,tags=tags,public=outcome))
        if outcome=='pass':
            return history,proposal
    return history,None


def selected():
    for row,m,c,src,fixed,_ in ownership.examples():
        grade=contracts.verifier(m,c)
        for label,start in [('raw',src),('clean',fixed)]:
            history,text=choose(start,lambda t:systems.check(grade,t,'public')['category'])
            yield dict(id=row['trial'],family=c.family,object=c.name,label=label,initial=pin(start),
                       attempts=history,selected=history[-1]['method'] if text else None,
                       source=pin(text) if text else None),m,c,text


def final(freeze):
    for (row,m,c,text),old in zip(selected(),freeze,strict=True):
        require(row==old,'Changed public selection')
        if text:
            grader=contracts.verifier(m,c)
            checks=[systems.check(grader,text,k)['category'] for k in ('terminal','heldout')]
            info=edge.inspect(text,edge.repeated(m,c))
            row.update(responses=checks,errors=info['errors'],
                       passed=not info['errors'] and checks==['pass','pass'])
        yield row


def sample():
    for row,m,c,text in selected():
        if row['label']!='raw' or not text:
            continue
        ports,rows,w,_=edge.repeated(m,c)
        tb,vec=probes.bench(ports,rows)
        tb=tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
        obs,_=probes.observe(ports,text,rows)
        targets=[r[-w:] for r in rows]
        yield dict(object=c.name,id=row['id'],label=row['selected'],source=pin(text),bench=pin(tb),
                   vectors=pin(vec),edges=len(rows),errors=sum(x!=y for x,y in zip(obs,targets,strict=True)),
                   expected=pin(str(targets)),open=pin(str(obs))),text,tb,vec


def audit(get,validate):
    freeze=get('owner-public.ndjson.gz')
    final_rows=get('owner-reviewed.ndjson.gz')
    if validate:
        require(list(final(freeze))==final_rows,'Changed control')
    by={}
    for row,old in zip(final_rows,freeze,strict=True):
        require(all(row[k]==v for k,v in old.items()),'Changed public choice')
        b=by.setdefault(row['label'],Counter())
        b.update(n=1,abstained=not row['selected'],verified=row.get('passed',False),
                 trials=len(row['attempts']),unchanged=row['initial']==row['source'])
    if (REPORT/'automatic-owner-vcs.ndjson.gz').exists():
        vcs=get('automatic-owner-vcs.ndjson.gz')
        if validate:
            for (meta,*_),receipt in zip(sample(),vcs,strict=True):
                require(all(receipt[k]==v for k,v in meta.items()),'Wrong industrial replay')
        by['vcs']=dict(n=len(vcs),agree=sum(r['open']==r['industrial'] for r in vcs))
    return by


if __name__=='__main__':
    from .qualification import files
    if sys.argv[1]=='freeze':
        rows=[r for r,_,_,_ in selected()]
        save(REPORT/'owner-public.ndjson.gz',rows)
    else:
        rows=list(final(files('owner-public')))
        save(REPORT/'owner-reviewed.ndjson.gz',rows)
    for row in rows:
        print(row['id'],row['label'],row['selected'],row.get('passed'))
