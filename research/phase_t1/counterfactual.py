"""A diagnostic of sensitivity to verbal contracts holding the erroneous program fixed."""
import argparse
from functools import lru_cache
import itertools
from pathlib import Path
import random
from transformers import AutoTokenizer
from research.phase_t0.audit import load,dump,file_digest
from research.phase_t0.data import write_rows
from .build import TRAIN,starts,prompt,alternatives
from .fit import read
from .freeze import keys,conflicts
from .verify import grade,emulate
from .plan import Plan


@lru_cache(None)
def match(pool):
    if len(pool)<2:
        return ()
    left=pool[0]
    best=match(pool[1:])
    for j,right in enumerate(pool[1:],1):
        if (left^right).bit_count()!=1:
            continue
        pairs=((left,right),)+match(pool[1:j]+pool[j+1:])
        if len(pairs)>len(best):
            best=pairs
    return best


def replace(x,initial,tag):
    name=x['object']
    form='repair' if initial else 'design'
    return dict(x,id=tag+'-'+x['id'],initial=initial,form=form,defects=None,
                template='binary-local-v1/'+form,prompt=prompt(name,x['index'],initial,form))


def build(storage,assets,out):
    panel=storage/'data/panel-v1'
    tok=AutoTokenizer.from_pretrained(assets/'models/qwen-coder-15-q4',local_files_only=True)
    out.mkdir(parents=True,exist_ok=False)
    original=list(load(panel/'train.jsonl'))
    train=original.copy()
    hybrid=original.copy()
    diagnostic=[]
    held=[x for k in ('valid','dev','final') for x in load(panel/(k+'.jsonl'))]
    old_faults={(x['object'],emulate(x['object'],x['initial'])) for x in original+held if x['initial']}
    for name in TRAIN:
        location={x['index']:i for i,x in enumerate(original) if x['object']==name and i%2}
        for j,k in enumerate(location.values()):
            if j in (0,1,2,3,10,11,12):
                hybrid[k]=replace(original[k],'','design')
        pairs=match(tuple(location))
        assert len(pairs)>=5
        for j,(a,b) in enumerate(pairs):
            first,second=location[a],location[b]
            initial=original[first]['initial']
            for k in [first,second]:
                train[k]=replace(original[k],initial,'shared')
            if j>=5:
                continue
            # Distinct diagnostic fault on a known rule. No target, prompt or initial from final.
            candidates=[v for idx in (b,a) for v,n in starts(name,idx)
                        if (name,emulate(name,v)) not in old_faults]
            new=candidates[0]
            old_faults.add((name,emulate(name,new)))
            for k in [first,second]:
                task=replace(original[k],new,'pair')
                diagnostic.append(dict(task,level='pair',answer=alternatives(name,task['index'])[-1]))
    valid=list(load(panel/'valid.jsonl'))
    meta={}
    heldkeys=[dict(keys(tok,x),level=x['level']) for x in held+diagnostic]
    for title,group in [('hybrid',hybrid),('shared',train),('dev',diagnostic),('valid',valid)]:
        for x in group:
            assert grade(x,x['answer'],assets/'icarus')['reward']==1
            if x['initial']:
                assert grade(x,x['initial'],assets/'icarus')['reward']==0
        if title in ('hybrid','shared'):
            assert [x['answer']for x in group]==[x['answer']for x in original]
            same=conflicts([keys(tok,x) for x in group],heldkeys)
            for k in ('input_tokens','prompt','label','text','initial','initial_behavior'):
                assert not same[k],(title,k,same[k])
        meta[title]=write_rows(out/(title+'.jsonl'),group)
    dump(out/'manifest.json',dict(files=meta,sources=read(panel/'manifest.json')['sources'],
         derived_from=file_digest(panel/'manifest.json'),purpose='paired diagnosis only'))
    dump(out/'freeze.json',dict(manifest=file_digest(out/'manifest.json'),
                                tokenizer=read(panel/'freeze.json')['tokenizer']))
    print('paired dev',len(diagnostic),'shared positions',sum(x['id'].startswith('shared') for x in train))


def plan(storage,assets,out,seeds):
    p=Plan(storage,assets,'Revision 1: changing spec with identical wrong starts; no-start and shared-fault interventions')
    for path in out.iterdir():
        p.pin(path)
    for seed in seeds:
        for strategy in ['canonical','hybrid','shared']:
            name=f'{strategy}-15-{seed}'
            data=out/(strategy+'.jsonl') if strategy!='canonical' else p.data/'train.jsonl'
            if strategy!='canonical':
                p.train(name,'15',data,96,seed=seed,middle=False)
            panel=p.data
            p.data=out
            p.score(name+'-pairs','15',storage/'runs'/name/'model/step-0096',data,panels=['dev'])
            p.data=panel
    return p


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('storage',type=Path)
    parser.add_argument('assets',type=Path)
    parser.add_argument('out',type=Path)
    a=parser.parse_args()
    build(a.storage,a.assets,a.out)
    plan(a.storage,a.assets,a.out,[21]).save(a.storage/'plans/r1a.json')
    plan(a.storage,a.assets,a.out,[22,23]).save(a.storage/'plans/r1b.json')
