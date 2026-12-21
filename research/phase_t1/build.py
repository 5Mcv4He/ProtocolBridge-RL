"""Freeze deterministic finite control panels. Artifact directory must be new."""
import argparse
from collections import Counter
from functools import lru_cache
import itertools
import json
from pathlib import Path
import random

from task_families.lin_service import logic
from research.phase_t0.audit import dump, file_digest
from research.phase_t0.data import write_rows
from .contracts import CATALOG, TRAIN, TRANSFER, EXTERNAL, rule, expr
from .verify import parse, emulate, grade, oracle
from .history import fingerprint, norm

SNAPSHOT='8db83c6ff9502d83784feaaaed0e2a7dd33e2fef'
V_SNAPSHOT='f5f90f9467da1232fb96cfffc21164375db51ab8'
LINEAGE=dict(fifo='fifo_checker_v1',irq='status_register_v1',apb='apb_register_bank_v1',
             dma='edge_contracts/stride_dma',scan='scan_shadow',burst='burst_audit',
             stamp='edge_contracts/timestamp_capture',slots='response_slots',
             watch='event_supervision',raster='framed_capture')
V_SOURCES={'slots','watch','raster'}


def assignment(name, body):
    return 'assign '+CATALOG[name][1]+' = '+body+';'


def invert(tree):
    return tree[1] if tree[0]=='~' else ('~',tree)


def rewrite(tree, at, action):
    if not at:
        op,x,y=tree
        if action=='dual':
            return ('~', ('|' if op=='&' else '&',invert(x),invert(y)))
        if action=='expand':
            return ('|',('&',x,invert(y)),('&',invert(x),y))
        if action=='factor':
            z,left,right=y
            return (z,(op,x,left),(op,x,right))
    branch=at[0]
    return tuple(rewrite(x,at[1:],action) if i==branch else x for i,x in enumerate(tree))


def sites(t,path=()):
    if isinstance(t,str):
        return
    if len(t)==3:
        yield path,'expand' if t[0]=='^' else 'dual'
        if t[0] in ('&','|') and isinstance(t[2],tuple) and t[2][0] in ('&','|') and t[2][0]!=t[0]:
            yield path,'factor'
    for k,x in enumerate(t[1:],1):
        yield from sites(x,path+(k,))


def render(t, parent=0):
    if isinstance(t,str):
        return t
    if t[0]=='~':
        return '~'+render(t[1],4)
    priority=logic.PRECEDENCE[t[0]]
    s=render(t[1],priority)+' '+t[0]+' '+render(t[2],priority)
    return '('+s+')' if parent>priority else s


@lru_cache(None)
def alternatives(name,index):
    source=assignment(name,expr(name,index))
    tree=parse(name,source)
    choices=[source]
    for path,action in sites(tree):
        text=assignment(name,render(rewrite(tree,path,action)).replace('~~',''))
        try:
            exact=emulate(name,text)==oracle(name,index)
        except logic.Invalid:
            continue
        assert exact
        if text not in choices:
            choices.append(text)
    return choices


def corrupt(tree, selected):
    if isinstance(tree,str):
        return ('~',tree) if tree in selected else tree
    if tree[0]=='~' and isinstance(tree[1],str) and tree[1] in selected:
        return tree[1]
    return (tree[0],*(corrupt(x,selected) for x in tree[1:]))


@lru_cache(None)
def starts(name,index):
    ins=CATALOG[name][0].split()
    gold=assignment(name,expr(name,index))
    tree=parse(name,gold)
    wanted={oracle(name,i) for i in range(32)}
    possible={}
    for n in (1,2,3):
        for selected in itertools.combinations(ins,n):
            text=assignment(name,render(corrupt(tree,selected)))
            result=emulate(name,text)
            if result not in wanted:
                possible.setdefault(result,(text,len(selected)))
        if len(possible)>=6:
            break
    # Stable, contract-dependent fault location. Avoid always inverting the first pin.
    order=list(possible.values())
    random.Random(f'{name}-{index}-fault-v2').shuffle(order)
    return order


def prompt(name,index,initial,form='repair'):
    ins,out=CATALOG[name][:2]
    language=(f'Binary inputs: {ins}. All combinations legal. Output exactly one assign {out} = expression; '
              'Use only these inputs, parentheses and bitwise ~ & | ^. No constants or comments.')
    spec=rule(name,index)
    if form=='design':
        return f'{language}\nImplement this one-bit rule for the current cycle.\n{spec}'
    return f'{spec}\n{language}\nRepair this faulty control equation:\n{initial}'


def sample(name,index,slot,layer,form='repair',choice=0):
    initial,defects=starts(name,index)[slot] if form=='repair' else ('',0)
    outputs=alternatives(name,index)
    answer=outputs[choice]
    return dict(id=f'{layer}-{name}-{index:02}-{form}-{slot}',object=name,index=index,
                level=layer,form=form,defects=defects,initial=initial,answer=answer,
                prompt=prompt(name,index,initial,form),behavior=fingerprint([CATALOG[name][:2],oracle(name,index)]),
                contract=fingerprint([name,rule(name,index)]),template='binary-local-v1/'+form,
                parent=LINEAGE[name],origin=V_SNAPSHOT if name in V_SOURCES else SNAPSHOT,
                difficulty=sum((index>>k)&1 for k in range(5)))


def panels():
    train,valid,dev,final=[],[],[],[]
    for n,name in enumerate(TRAIN):
        rng=random.Random(20261222+n)
        options=list(range(24))
        rng.shuffle(options)
        selected=options[:16]
        for j,i in enumerate(selected):
            train.extend(sample(name,i,k,'train') for k in (0,1))
            if j<4:
                final.append(sample(name,i,2,'G2',choice=-1))
            elif j<10:
                final.append(sample(name,i,0,'G4','design',-1))
            elif j<13:
                dev.append(sample(name,i,2,'G2',choice=-1))
            else:
                dev.append(sample(name,i,0,'G4','design',-1))
        for i in options[16:20]:
            final.extend(sample(name,i,k,'G1') for k in (0,1))
        for i in options[20:22]:
            valid.append(sample(name,i,0,'valid'))
        for i in options[22:]:
            dev.append(sample(name,i,0,'G1'))
        for i in range(24,32):
            (final if i<30 else dev).append(sample(name,i,0,'G3'))
    for name in TRANSFER+EXTERNAL:
        for i in random.Random(20261222).sample(range(32),16):
            final.append(sample(name,i,0,'G5' if name in TRANSFER else 'G6'))
    memory=[dict(t,id='memory-'+t['id'],level='G0') for t in train[::8]]
    return dict(train=train,valid=valid,dev=dev,final=final,memory=memory)


def controls(prefix,out):
    with (out/'controls.jsonl').open('x') as log:
        for name in CATALOG:
            for i in range(32):
                tests=[]
                for which,source in [('positive',alternatives(name,i)[0]),
                                     ('alternative',alternatives(name,i)[-1]),
                                     ('negative',starts(name,i)[0][0]),('invalid','assign x = ;')]:
                    r=grade(dict(object=name,index=i),source,prefix)
                    assert r['reward']=={'positive':1,'alternative':1,'negative':0,'invalid':None}[which],(name,i,which)
                    tests.append([which,r['reward'],r['errors']])
                log.write(json.dumps([name,i,tests])+'\n')
                log.flush()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('--prefix',required=True,type=Path)
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    sets=panels()
    assert len({(n,oracle(n,i)) for n in CATALOG for i in range(32)})==320
    for name,group in sets.items():
        print(name,len(group),Counter(x['level'] for x in group),flush=True)
        assert len({x['prompt'] for x in group})==len(group)
        for x in group:
            assert grade(x,x['answer'],args.prefix)['reward']==1
            if x['initial']:
                assert grade(x,x['initial'],args.prefix)['reward']==0
    controls(args.prefix,args.out)
    hashes={k:write_rows(args.out/(k+'.jsonl'),v) for k,v in sets.items()}
    sources={n:file_digest(Path(__file__).with_name(n+'.py')) for n in ['contracts','verify','build']}
    dump(args.out/'manifest.json',dict(files=hashes,sources=sources,controls=file_digest(args.out/'controls.jsonl')))


if __name__=='__main__':
    main()
