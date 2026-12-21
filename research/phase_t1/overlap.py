"""Cross-field audit on the representations actually consumed by the local model."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import argparse
import re
import unicodedata
from transformers import AutoTokenizer
from research.phase_t0.audit import load,file_digest,dump
from .fit import encode_row
from .history import fingerprint
from .verify import emulate


def dense(text):
    return ''.join(unicodedata.normalize('NFKC',text).split())


def features(tok,x):
    tokens,pos=encode_row(tok,x)
    raw=x['initial']
    v=dict(prompt=x['prompt'],dense=dense(x['prompt']),tokens=tuple(tokens[:pos]),
           target=x['answer'].strip(),compact=dense(x['answer']),label=tuple(tokens[pos:]),
           contract=x['contract'],obj=x['object'],behavior=x.get('behavior',x['contract']),
           surface=x.get('template'),level=x['level'],start=dense(raw) if raw else None)
    if raw and x['object'] not in ('stereo','irq_set','irq_clear','drop','spill','rise','filter'):
        v['function']=fingerprint([x['object'],emulate(x['object'],raw)])
    return v


def compare(training,panel):
    result={}
    for a,b in [(k,k) for k in ['prompt','dense','tokens','target','compact','label','contract',
                                 'obj','behavior','surface','start','function']]+[('start','compact'),('compact','start')]:
        known={x.get(a) for x in training}-{None}
        count=Counter(x['level'] for x in panel if x.get(b) in known)
        if count:
            result[a+'-'+b]=count
    # Exact complete assignment inside prompts, ignoring whitespace and template delimiters.
    for label,inputs,targets in [('train_answer_in_test_prompt',panel,training),
                                 ('test_answer_in_train_prompt',training,panel)]:
        answers={x['compact'] for x in targets}
        total=sum(any(y in x['dense'] for y in answers)for x in inputs)
        if total:
            result[label]=total
    for group,key in [(training,'self_train'),(panel,'self_test')]:
        n=sum(x['compact'] in x['dense'] for x in group)
        if n:
            result[key]=n
    return result


def inspect(storage,assets,out):
    tok=AutoTokenizer.from_pretrained(assets/'models/qwen-coder-15-q4',local_files_only=True)
    root=storage/'data'
    @lru_cache(None)
    def get(path):
        return [features(tok,x) for x in load(path)]
    catalog={}
    for d in sorted(root.iterdir()):
        if not d.is_dir():
            continue
        for path in sorted(d.glob('*.jsonl')):
            if path.stem in ('controls','lineage'):
                continue
            key=d.name+'-'+path.stem
            g=get(path)
            catalog[key]=dict(sha=file_digest(path),n=len(g),prompts=len({x['tokens']for x in g}),
                     labels=len({x['label']for x in g}),contracts=len({x['contract']for x in g}),
                     prompts_n=sorted(len(x['tokens']) for x in g),labels_n=sorted(len(x['label']) for x in g))
    report={}
    for name in ['strategies-v1','r1-v1','r2-v1','coverage-v1','alignment-v1','history-v1']:
        for p in sorted((root/name).glob('*.jsonl')):
            if p.stem in ['dev','valid','lineage']:
                continue
            training=get(p)
            target_sets=['history-v1/dev','history-v1/valid'] if name=='history-v1' else [
                'panel-v1/dev','panel-v1/valid','panel-v1/final','blocked-v1/final','native-v1/native',
                'r1-v1/dev','r2-v1/dev','alignment-v1/dev']
            for q in target_sets:
                held=get(root/(q+'.jsonl'))
                state=compare(training,held)
                key=name+'-'+p.stem+'--'+q.replace('/','-')
                report[key]=state
                assert not set(state)&{'prompt-prompt','tokens-tokens','label-label','target-target'}
                if p.stem!='format':
                    assert not state.get('self_train')
                assert not state.get('self_test')
                surprises={k:v for k,v in state.items()if k not in ('obj-obj','surface-surface',
                       'behavior-behavior','contract-contract','self_train')}
                if surprises:
                    print(key,surprises)
    assert not out.exists()
    dump(out,dict(files=catalog,comparisons=report))
    print(len(catalog),len(report))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('storage','assets','out'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    inspect(a.storage,a.assets,a.out)
