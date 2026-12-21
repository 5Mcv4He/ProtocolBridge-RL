"""Same target sequence, same faulty functions, swap the algebra of each draft."""
import argparse
from collections import Counter
from pathlib import Path
from transformers import AutoTokenizer
from research.phase_t0.audit import dump,file_digest,load
from research.phase_t0.data import write_rows
from .build import alternatives,assignment,corrupt,parse,render,starts
from .contracts import CATALOG
from .counterfactual import replace
from .fit import read
from .freeze import keys,conflicts
from .plan import Plan
from .verify import grade,emulate
import itertools


def transform(x,answer):
    name=x['object']
    src=x['initial']
    choices=alternatives(name,x['index'])
    target=parse(name,choices[0])
    alt=parse(name,answer)
    for selected in itertools.combinations(CATALOG[name][0].split(),x['defects']):
        if assignment(name,render(corrupt(target,selected)))==src:
            new=assignment(name,render(corrupt(alt,selected)))
            assert emulate(name,new)==emulate(name,src)
            return new
    raise ValueError(x['id'])


def design(storage,assets):
    root=storage/'data'
    out=root/'alignment-v1'
    out.mkdir()
    p=root/'panel-v1'
    mixed=list(load(root/'strategies-v1/mixed.jsonl'))
    aligned,crossed=[],[]
    tok=AutoTokenizer.from_pretrained(assets/'models/qwen-coder-15-q4',local_files_only=True)
    for a,b in zip(mixed[::2],mixed[1::2],strict=True):
        assert a['contract']==b['contract']
        draft=transform(a,b['answer'])
        for items,source in [(aligned,(a['initial'],draft)),(crossed,(draft,a['initial']))]:
            for j,text in enumerate(source):
                row=replace(a,text,'style'+str(j))
                items.append(dict(row,answer=(a,b)[j]['answer'],defects=a['defects']))
    assert Counter(x['prompt']for x in aligned)==Counter(x['prompt']for x in crossed)
    assert [x['answer']for x in aligned]==[x['answer']for x in crossed]==[x['answer']for x in mixed]
    dev=[]
    for x in load(p/'dev.jsonl'):
        if not x['initial']:
            continue
        choices=alternatives(x['object'],x['index'])
        draft=transform(x,choices[-1])
        dev.append(replace(x,draft,'rewritten'))
    assert len(dev)==42
    held=dev+[x for f in sorted(root.glob('*/*.jsonl')) if f.stem in ('dev','valid','final')
              and f.parent.name!='history-v1' for x in load(f)]
    right=[dict(keys(tok,x),level=x['level']) for x in held]
    stats={}
    files={}
    for title,g in [('aligned',aligned),('crossed',crossed),('dev',dev)]:
        vals=[keys(tok,x)for x in g]
        if title!='dev':
            audit=conflicts(vals,right)
            for k in ('label','text','normalized_label','prompt','normalized','input_tokens','initial','initial_behavior'):
                assert not audit[k],(k,audit[k])
        for x in g:
            assert grade(x,x['initial'],assets/'icarus')['reward']==0
            assert grade(x,x['answer'],assets/'icarus')['reward']==1
        files[title]=write_rows(out/(title+'.jsonl'),g)
        stats[title]=dict(n=len(g),prompts=len({x['prompt']for x in g}),faults=len({v['initial_behavior']for v in vals}),
                     labels=sum(x['labels']for x in vals),prompt_tokens=sum(x['prompt_size'] for x in vals))
    assert stats['aligned']==stats['crossed']
    files['valid']=write_rows(out/'valid.jsonl',load(p/'valid.jsonl'))
    dump(out/'manifest.json',dict(files=files,sources=read(p/'manifest.json')['sources'],stats=stats,
          changed=sum(a['initial']!=b['initial']for a,b in zip(aligned,crossed,strict=True))//2,
          dev_changed=sum(x['initial']!=y['initial']for x,y in zip(dev,[v for v in load(p/'dev.jsonl') if v['initial']],strict=True))))
    dump(out/'freeze.json',dict(manifest=file_digest(out/'manifest.json'),tokenizer=read(p/'freeze.json')['tokenizer']))
    print(stats)
    plan=Plan(storage,assets,'R3: cross input rendering and answer form without changing budgets')
    for file in out.iterdir():
        plan.pin(file)
    for seed in (21,22,23):
        for style in ['aligned','crossed','canonical','dedup','mixed']:
            name=f'{style}-15-{seed}'
            folder=out if style in ('aligned','crossed') else root/'strategies-v1'
            train=folder/(style+'.jsonl')
            plan.pin(train)
            if folder==out:
                plan.train(name,'15',train,96,seed=seed,middle=False)
            plan.data=out
            plan.score(name+'-rewritten','15',storage/'runs'/name/'model/step-0096',train,panels=['dev'])
            plan.data=p
    plan.save(storage/'plans/alignment.json')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('storage','assets'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    design(a.storage,a.assets)
