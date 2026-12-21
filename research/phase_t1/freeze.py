"""Disjointness checks on the consumer representation and raw engineering structure."""
import argparse
from collections import Counter
from pathlib import Path
import json
from transformers import AutoTokenizer
from research.phase_t0.audit import file_digest, load
from .fit import encode_row, read
from .history import fingerprint, norm
from .verify import emulate


def keys(tok,row):
    tokens,bound=encode_row(tok,row)
    initial=row.get('initial')
    info = dict(prompt=fingerprint(row['prompt']),normalized=fingerprint(norm(row['prompt'])),
                input_tokens=fingerprint(tokens[:bound]),label=fingerprint(tokens[bound:]),
                text=fingerprint(row['answer']),normalized_label=fingerprint(norm(row['answer'])),
                behavior=row['behavior'],contract=row['contract'],parent=row['parent'],
                template=row['template'],object=row['object'],prompt_size=bound,labels=len(tokens)-bound)
    if initial:
        info['initial']=fingerprint(initial)
        info['initial_behavior']=fingerprint([row['object'],emulate(row['object'],initial)])
    return info


def conflicts(left,right):
    audit={}
    for k in ['prompt','normalized','input_tokens','label','text','normalized_label','initial',
              'initial_behavior','behavior','contract','parent','template','object']:
        known={x[k] for x in left if k in x}
        audit[k]=dict(Counter(x['level'] for x in right if x.get(k) in known))
    return audit


def check(d,model):
    tok=AutoTokenizer.from_pretrained(model,local_files_only=True)
    manifest=read(d/'manifest.json')
    for module,sha in manifest['sources'].items():
        assert file_digest(Path(__file__).with_name(module+'.py'))==sha
    assert file_digest(d/'controls.jsonl')==manifest['controls']
    assert sum(1 for _ in load(d/'controls.jsonl'))==320
    groups={}
    for k,h in manifest['files'].items():
        path=d/(k+'.jsonl')
        assert file_digest(path)==h
        groups[k]=[dict(keys(tok,x),level=x['level']) for x in load(path)]
    assert len(groups['final'])==208
    audit={}
    for lhs,rhs in [('train','final'),('train','valid'),('train','dev'),('dev','final'),('valid','final')]:
        result=conflicts(groups[lhs],groups[rhs])
        audit[lhs+'-'+rhs]=result
        for key in ['prompt','normalized','input_tokens','label','text','normalized_label','initial']:
            assert not result[key],(lhs,rhs,key,result[key])
        for key in ['behavior','contract']:
            assert set(result[key]) <= {'G2','G4'}
        for key in ['parent','object']:
            assert not set(result[key]) & {'G5','G6'}
    return dict(manifest=file_digest(d/'manifest.json'),tokenizer=file_digest(model/'tokenizer.json'),
                checks=audit,sizes={k:len(v) for k,v in groups.items()},
                exposure='G2 and G4 share trained behaviors. All panels share a rendering framework.')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('data',type=Path)
    p.add_argument('model',type=Path)
    a=p.parse_args()
    receipt=check(a.data,a.model)
    with (a.data/'freeze.json').open('x') as f:
        json.dump(receipt,f,indent=2)
    print(receipt['checks']['train-final'])
