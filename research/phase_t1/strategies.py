"""Construct matched SFT arms from admitted positions only. No holdout model scores."""
import argparse
from collections import Counter
import itertools
from pathlib import Path
import random
from transformers import AutoTokenizer
from research.phase_t0.audit import load,dump,file_digest
from research.phase_t0.data import write_rows
from .build import alternatives,TRAIN,assignment,render,parse
from .fit import read,encode_row
from .freeze import keys,conflicts
from .verify import grade


def nested(g):
    # Spread selections across each object's own active-rule distribution.
    pool=sorted(range(len(g)),key=lambda i:g[i]['difficulty'])
    return [pool[i] for i in [1,6,10,14,3,4,8,12,0,2,5,7,9,11,13,15]]


def build(panel,tok):
    train=list(load(panel/'train.jsonl'))
    formulations={}
    arms={k:[] for k in ['mixed','fixed-a','fixed-b','dedup','format','low24','mid48','low24multi']}
    for n,name in enumerate(TRAIN):
        rows=[x for x in train if x['object']==name]
        order=nested(rows[::2])
        for k,first in enumerate(rows[::2]):
            i=first['index']
            choices=alternatives(name,i)
            # Last variant is reserved by construction, never query evaluation labels.
            available=choices[:-1]
            default=first['answer']
            assert default==available[0]
            if len(available)==1:
                # Simplest two-input equation: retain its only training expression.
                alt=default
            else:
                alt=min(available[1:],key=lambda y:len(tok.encode(y)))
            formulations[first['contract']]=[default,alt]
            for pos in range(2):
                row=rows[2*k+pos]
                assert row['contract']==first['contract']
                arms['mixed'].append(dict(row,answer=alt if pos else default))
                arms['fixed-a'].append(dict(row,answer=alt if k%2 else default))
                arms['fixed-b'].append(dict(row,answer=default if k%2 else alt))
                arms['dedup'].append(first)
                # A legal identity task, no hidden incorrect label posing as a repair.
                sample=row['initial']
                request=('Copy this existing single-bit assignment exactly. This is transcription only. '
                         'Do not repair or simplify its logic. Reproduce just the given statement.\n'+sample)
                arms['format'].append(dict(id='copy-'+row['id'],object=name,form='copy',prompt=request,
                          answer=sample,initial='',level='format',index=i,
                          contract='copy-'+row['id'],behavior='copy',parent=name,template='copy'))
                for label,width in [('low24',4),('mid48',8)]:
                    if k not in order[:width]:
                        continue
                    arms[label].extend([row]*(16//width))
                    if width==4:
                        for m in range(4):
                            arms['low24multi'].append(dict(row,answer=available[m%len(available)]))
    rng=random.Random(71)
    shuffled=train.copy()
    rng.shuffle(shuffled)
    rank=lambda x:x['difficulty']
    ordered=sorted(shuffled,key=rank)
    arms['easyfirst']=ordered
    arms['hardfirst']=sorted(shuffled,key=rank,reverse=True)
    arms['easyonly']=ordered[:96]*2
    arms['hardonly']=ordered[96:]*2
    return arms


def run(panel,assets,out):
    out.mkdir(parents=True,exist_ok=False)
    assert read(panel/'freeze.json')['manifest']==file_digest(panel/'manifest.json')
    tok=AutoTokenizer.from_pretrained(assets/'models/qwen-coder-15-q4',local_files_only=True)
    held=[dict(keys(tok,x),level=x['level']) for n in ('valid','dev','final') for x in load(panel/(n+'.jsonl'))]
    report={}
    arms=build(panel,tok)
    arms['canonical']=list(load(panel/'train.jsonl'))
    for name,group in arms.items():
        assert len(group)==192
        representations=[keys(tok,x) for x in group]
        overlap=conflicts(representations,held)
        for k in ('label','normalized_label','text','prompt','input_tokens','normalized','initial','initial_behavior'):
            assert not overlap[k],(name,k,overlap[k])
        assert set(overlap['behavior']) <= {'G2','G4'}
        for x in group:
            if name=='format':
                assert x['answer']==x['prompt'].splitlines()[-1]
                parse(x['object'],x['answer'])
            else:
                assert grade(x,x['answer'],assets/'icarus')['reward']==1
        h=write_rows(out/(name+'.jsonl'),group)
        report[name]=dict(sha=h,records=len(group),inputs=len({x['prompt']for x in group}),
                          behaviors=len({x['behavior']for x in group}),labels=len({x['answer']for x in group}),
                          lengths=[sum(x[k] for x in representations) for k in ('prompt_size','labels')],
                          overlap=overlap,difficulty=Counter(x.get('difficulty')for x in group))
        print(name,report[name]['lengths'],report[name]['labels'],flush=True)
    assert sum(report[k]['lengths'][1] for k in ['fixed-a','fixed-b'])==2*report['mixed']['lengths'][1]
    dump(out/'manifest.json',report)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('panel','assets','out'):
        p.add_argument(arg,type=Path)
    a=p.parse_args()
    run(a.panel,a.assets,a.out)
