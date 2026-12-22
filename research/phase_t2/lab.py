"""Two-action fault isolation lab. The observation is one public DUT measurement."""
from pathlib import Path
from collections import Counter
import sys,random,hashlib
from .panel import load,save,TRAIN,grade,oracle,emulate,CATALOG,read
from .queue import write,sha
from .rubric import version
from research.phase_t1.verify import simulate,domain
from research.phase_t1 import native

def build_native(t1,tools):
    old=load(t1/'data/native-v1/native.jsonl')
    for kind in native.generate.RULES:
        cell=native.generate.Cell(kind)
        used={native.behavior(cell,x['initial'])for x in old if x['object']==kind}
        answer=native.law(cell,'launch & (late | ~slow)')
        n=0
        for event in ['launch | (late & ~slow)','(launch & late) | ~slow','late & ~slow',
                      'launch & ~(late & slow)','launch ^ (late | ~slow)','launch & slow']:
            s=native.law(cell,event)
            v=native.behavior(cell,s)
            if v in used or v==native.truth(cell):continue
            used.add(v)
            row=dict(object=kind,contract=cell.name,form='native',group=kind,side=n,
                     initial=s,answer=answer,prompt=native.spec(cell,s),edit=None)
            v=native.assess(row,s,tools/'icarus')
            assert v['reward']==0 and native.assess(row,answer,tools/'icarus')['reward']==1
            row['errors']=v['errors']
            yield row
            n+=1
            if n==4:break
        assert n==4

def labdata(rows,prefix,stage):
    # Two independently failing implementations per contract. The correct target never enters the prompt.
    rng=random.Random('fault-isolation-02-'+stage)
    pairs={}
    for x in rows:
        if x['form'] in ('local','foreign'):
            pairs.setdefault(x['contract'],{})[x['form']]=x
    for code,pair in pairs.items():
        x=pair['local']
        n=x['object']
        implementations=[x['initial'],pair['foreign']['initial']]
        rng.shuffle(implementations)
        values=[emulate(n,v)for v in implementations]
        assert values[0]!=values[1] and oracle(n,x['index']) not in values
        assert values==[simulate(prefix,n,v)for v in implementations]
        diff=[i for i,(a,b)in enumerate(zip(*values)) if a!=b]
        same=[i for i,(a,b)in enumerate(zip(*values)) if a==b]
        assert len(diff)>=1 and len(same)>=3,(code,len(diff),len(same))
        indices=rng.sample(diff,1)+rng.sample(same,3)
        rng.shuffle(indices)
        bits=list(domain(n))
        vectors=[''.join(map(str,map(int,bits[i])))for i in indices]
        predictions=[[int(v[i])for v in values] for i in indices]
        # Show both hypotheses' public predictions, but no DUT identity, selected result, score or terminal criterion code.
        for hidden in (0,1):
            yield dict(id=code+'-'+str(hidden),contract=code,object=n,hidden=hidden,indices=indices,
                       vectors=vectors,predictions=predictions,rtl=implementations,
                       level='known' if n in TRAIN else 'transfer')

def query(row,action,prefix):
    assert 0<=action<4
    src=row['rtl'][row['hidden']]
    actual=int(simulate(prefix,row['object'],src)[row['indices'][action]])
    return dict(version=version(src),action=action,value=actual)

def adjudicate(row,obs,decision,prior=()):
    """Terminal identity checked against full truth; ignore unbound or duplicated evidence."""
    n=row['object']
    src=row['rtl'][row['hidden']]
    valid=bool(obs and obs.get('version')==version(src) and obs.get('action') in range(4))
    if valid:
        i=obs['action']
        valid=obs.get('value')==int(emulate(n,src)[row['indices'][i]])
    fresh=valid and (obs['version'],obs['action'])not in prior
    discriminates=bool(fresh and len(set(row['predictions'][i]))==2)
    submitted=decision in (0,1)
    strict=int(submitted and emulate(n,row['rtl'][decision])==emulate(n,src))
    supported=int(discriminates and submitted and row['predictions'][i][decision]==obs['value'])
    return dict(bound=valid,fresh=fresh,informative=int(discriminates),submitted=submitted,
                strict=strict,supported=supported,process=int(discriminates and submitted),
                joint=int(strict and supported))

def bonus(v,method):
    # Separate observable progress from the unmodified strict terminal result.
    if method=='test':return .65*v['strict']+.35*v['process']
    if method=='evidence':return .65*v['strict']+.35*v['joint']
    return float(v['strict'])

def intro(x):
    options=' '.join(f'{a}={s}({u},{v})'for a,s,(u,v)in zip('WXYZ',x['vectors'],x['predictions']))
    return ('Diagnose the one-bit DUT. It implements version A or B. '
            'Select a test where A and B predict different outputs. '
            'Each vector lists (A,B) predictions. Then identify the version from the measured bit.\n'
            +'Pins: '+CATALOG[x['object']][0]+'\n'+options+'\nTest letter:')

def follow(value):
    return f'\nMeasured bit: {value}\nWhich version, A or B? Answer:'

def setup(root,assets,t1):
    save(root/'native.jsonl',build_native(t1,assets))
    docs={}
    for key in ['train','dev','locked']:
        rows=list(labdata(load(root/f'v2/{key}.jsonl'),assets/'icarus',key))
        dest=root/f'lab-{key}.jsonl'
        for x in rows:
            assert len(set(x['vectors']))==4
            for i in range(4):
                obs=query(x,i,assets/'icarus')
                yes=adjudicate(x,obs,x['hidden'])
                no=adjudicate(x,obs,1-x['hidden'])
                assert yes['strict'] and not no['strict'] and not no['joint']
                assert not adjudicate(x,obs,None)['process']
                assert not adjudicate(x,dict(obs,version='bad'),x['hidden'])['fresh']
                assert not adjudicate(x,obs,x['hidden'],[(obs['version'],i)])['process']
        save(dest,rows)
        docs[key]=[len(rows),sha(dest)]
    write(root/'lab.json',docs)
    print({k:v[0]for k,v in docs.items()})

if __name__=='__main__':setup(*map(Path,sys.argv[1:]))
