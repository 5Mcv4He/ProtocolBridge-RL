"""Paired counterfactual contracts. Build without exposing results to the learner."""
from collections import Counter
import itertools,json,random,re
from functools import lru_cache
from pathlib import Path
from research.phase_t1.build import (assignment,alternatives,starts,render,sites,rewrite,
    CATALOG,TRAIN,expr,rule,prompt)
from research.phase_t1.verify import grade,oracle,emulate,parse
from research.phase_t1.contracts import bits
from research.phase_t1.ambiguity import DRAFTS
from research.phase_t0.audit import file_digest

def read(p):
    return json.loads(p.read_text())

def load(p):
    return [json.loads(x) for x in p.read_text().splitlines()]

def save(p,items):
    with p.open('x') as f:
        for x in items:
            f.write(json.dumps(x,sort_keys=True)+'\n')

def gold(n,i):
    return assignment(n,expr(n,i))

@lru_cache(8192)
def dist(a,b):
    # Levenshtein on RTL lexemes, independent of subword tokenization.
    a,b=[re.findall(r'\w+|[^\w\s]',s) for s in (a,b)]
    d=list(range(len(a)+1))
    for t in b:
        e=[d[0]+1]
        for j,w in enumerate(a):
            e.append(min(d[j+1]+1,e[-1]+1,d[j]+(w!=t)))
        d=e
    return d[-1]

@lru_cache(None)
def pair(indices):
    if not indices:return (0,())
    a=indices[0]
    opts=[]
    for j,b in enumerate(indices[1:],1):
        score,p=pair(indices[1:j]+indices[j+1:])
        opts.append((score+(a^b).bit_count()**2,((a,b),)+p))
    return min(opts)

def costs(n,i,s):
    g=oracle(n,i)
    return dist(s,gold(n,i)),sum(x!=y for x,y in zip(g,emulate(n,s)))

def transform(n,s):
    tree=parse(n,s)
    for path,action in sites(tree):
        alt=assignment(n,render(rewrite(tree,path,action)).replace('~~',''))
        if alt!=s and emulate(n,alt)==emulate(n,s):
            return alt
    return assignment(n,'~(~('+s.split('=')[1][:-1]+'))')

def bridge(n,a,b,reserved,prior):
    # Choose faulty expressions from both contracts. Exclude *every* valid rule and known faulty functions.
    seen=set(reserved)
    candidates=[]
    def fresh(s):
        return all(prompt(n,i,s) not in prior for i in (a,b))
    for i in [a,b]:
        src=gold(n,i)
        pins=CATALOG[n][0].split()
        changed=[re.sub(r'\b'+pin+r'\b',other,src,1) for pin in pins if pin in src
                 for other in pins if other!=pin]
        for s in [t[0] for t in starts(n,i)]+changed:
            if not fresh(s): continue
            v=emulate(n,s)
            if v in seen or not any(v) or v in {oracle(n,k) for k in range(32)}:continue
            seen.add(v)
            x,y=costs(n,a,s),costs(n,b,s)
            key=abs(x[0]-y[0])+abs(x[1]-y[1])/8+.15*(x[0]+y[0])
            candidates.append((key,s))
    if len(candidates)<2:raise ValueError((n,a,b))
    first=min(candidates)[1]
    # Different non-polarity defect, including wrong control, missing enable or priority.
    pins=CATALOG[n][0].split()
    extra=[]
    for i in (a,b):
        for j in range(5):
            body=expr(n,i^(1<<j))
            for q in pins[:3]:
                s=assignment(n,'('+body+') & ~'+q)
                v=emulate(n,s)
                if not fresh(s) or v in seen or v in {oracle(n,k) for k in range(32)} or not any(v):continue
                seen.add(v)
                x,y=costs(n,a,s),costs(n,b,s)
                extra.append((abs(x[0]-y[0])+abs(x[1]-y[1])/8+.2*(x[0]+y[0]),s))
    second=min(extra or sorted(candidates)[1:])[1]
    reserved.update([emulate(n,s) for s in (first,second)])
    return first,second

def make(n,i,s,form,group,side):
    text=prompt(n,i,s,'repair' if s else 'design')
    pins,out,title,options=CATALOG[n]
    if form=='words':
        alt=title+'\nApply each of the following requirements:\n'+'\n'.join(
            '* '+v[k] for v,k in reversed(list(zip(options,bits(i)))))
        text=text.replace(rule(n,i),alt)
    if form=='blind':text=text.replace(rule(n,i),'[specification omitted]')
    if form=='gap':
        text=text.split('Implement this')[0]+rule(n,i)+f'\nFill the missing RHS and return the full statement: assign {out} = <missing>;'
    d,e=costs(n,i,s) if s else (None,None)
    return dict(object=n,index=i,contract=f'{n}-{i}',group=group,side=side,form=form,
                initial=s,prompt=text,answer=gold(n,i),edit=d,errors=e)

def create(out,t1,tools):
    out.mkdir(parents=True)
    old=load(t1/'data/panel-v1/train.jsonl')
    prior={x['prompt'] for folder in ('panel-v1','r1-v1','r2-v1','blocked-v1','alignment-v1')
           for f in (t1/'data'/folder).glob('*.jsonl') if f.stem in ('dev','final','valid')
           for x in load(f)}
    sets={k:[] for k in ('train','dev','locked','valid')}
    audit=Counter()
    for n in CATALOG:
        original={(x['index'],j):x['initial']for j,block in enumerate((old[::2],old[1::2])) for x in block if x['object']==n}
        used={emulate(n,s) for s in original.values()}
        if n in TRAIN:
            used.update(emulate(n,assignment(n,s)) for s in DRAFTS[n])
            tr=tuple(dict.fromkeys(i for i,j in original))
            rest=sorted(set(range(24))-set(tr))
            partition=dict(train=tr,dev=tuple(rest[:4]),valid=tuple(rest[4:6]),locked=tuple(range(24,32)))
        else:
            partition=dict(locked=(1,3,4,6,9,13))
        for stage,ids in partition.items():
            for j,(a,b) in enumerate(pair(ids)[1]):
                group=f'{stage}-{n}-{j}'
                assert oracle(n,a)!=oracle(n,b)
                s,t=bridge(n,a,b,used,prior)
                alt=transform(n,s)
                assert s!=alt and emulate(n,s)==emulate(n,alt)
                for side,i in enumerate([a,b]):
                    fields=dict(paired=s,foreign=t,rewrite=alt,words=s,design='',gap='',blind=s)
                    if stage=='train':
                        fields.update(local=original[i,0],local2=original[i,1],
                            common=assignment(n,DRAFTS[n][0]),common2=assignment(n,DRAFTS[n][1]))
                        fields.pop('blind')
                    elif stage=='valid':
                        fields=dict(paired=s)
                    else:
                        start=next(x for x,_ in starts(n,i) if emulate(n,x) not in used and prompt(n,i,x) not in prior)
                        used.add(emulate(n,start))
                        fields['local']=start
                    for f,x in fields.items():
                        row=make(n,i,x,f,group,side)
                        assert grade(row,row['answer'],tools)['reward']==1
                        assert not x or grade(row,x,tools)['reward']==0
                        sets[stage].append(row)
                        audit[stage]+=1
    assert not {x['prompt'] for x in sets['locked']} & prior
    for stage,rows in sets.items():
        save(out/(stage+'.jsonl'),rows)
    for key in ('contract','prompt','answer','initial','function'):
        def ids(rows):
            return {(x['object'],emulate(x['object'],x['initial']) if key=='function' else x[key])
                    for x in rows if x['initial'] or key not in ('function','initial')}
        for a,b in itertools.combinations(sets,2):
            assert not ids(sets[a])&ids(sets[b]),(key,a,b)
    train=sets['train']
    arms=dict(paired=['paired','foreign'],mixed=['local','common'],hybrid=['paired','design'],
              diverse=['local','foreign'],broad=['paired','foreign','local','design'],
              paraphrase=['paired','words'],local=['local','local2'],common=['common','common2'])
    for tag,forms in arms.items():
        save(out/(tag+'.jsonl'),[x for x in train if x['form'] in forms])
    narrow=[x for x in train if x['form'] in arms['paired'] and int(x['group'].split('-')[-1])%2==0]
    save(out/'half.jsonl',narrow)
    save(out/'repeat.jsonl',narrow*2)
    meta={p.name:file_digest(p) for p in sorted(out.glob('*.jsonl'))}
    (out/'manifest.json').write_text(json.dumps(meta,indent=2))
    print(audit)

if __name__=='__main__':
    import sys
    create(*map(Path,sys.argv[1:]))
