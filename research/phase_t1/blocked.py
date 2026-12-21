"""A second, paired holdout removing information from the repair scaffold."""
import argparse
from collections import Counter
from pathlib import Path
from transformers import AutoTokenizer
from research.phase_t0.audit import load,dump,file_digest
from research.phase_t0.data import write_rows
from .build import assignment
from .counterfactual import replace
from .fit import read
from .freeze import keys,conflicts
from .verify import grade,oracle,emulate

PARTIAL={
    'fifo':'push & pop',
    'irq':'evt & ~ack',
    'apb':'access & ready',
    'dma':'active & tail',
    'scan':'host & host_bit | shift & shifted',
    'burst':'beat & last_word',
    'stamp':'capture & armed',
    'slots':'req & complete',
    'watch':'tick & enable',
    'raster':'active & eol',
}


def build(storage,assets):
    d=storage/'data'
    p=d/'panel-v1'
    out=d/'blocked-v1'
    out.mkdir()
    manifest=read(p/'manifest.json')
    assert file_digest(p/'final.jsonl')==manifest['files']['final']
    assert file_digest(p/'manifest.json')==read(p/'freeze.json')['manifest']
    group=[]
    sources=[]
    seen=set()
    for x in load(p/'final.jsonl'):
        if x['level'] not in ('G1','G3','G5','G6') or x['contract'] in seen:
            continue
        seen.add(x['contract'])
        name=x['object']
        src=assignment(name,PARTIAL[name])
        assert all(emulate(name,src)!=oracle(name,i) for i in range(32))
        y=replace(x,src,'blocked')
        assert grade(y,src,assets/'icarus')['reward']==0
        assert grade(y,y['answer'],assets/'icarus')['reward']==1
        group.append(y)
        sources.append(x['id'])
    assert len(group)==len({x['behavior'] for x in group})==124
    assert len({x['initial']for x in group})==10
    tok=AutoTokenizer.from_pretrained(assets/'models/qwen-coder-15-q4',local_files_only=True)
    right=[dict(keys(tok,x),level=x['level']) for x in group]
    train=[x for n in ('strategies-v1','r1-v1','r2-v1') for f in sorted((d/n).glob('*.jsonl'))
           if f.stem not in ('valid','dev') for x in load(f)]
    audit=conflicts([keys(tok,x)for x in train],right)
    assert all(not v for k,v in audit.items() if k not in ('parent','template','object'))
    paths={'final':write_rows(out/'final.jsonl',group),'valid':write_rows(out/'valid.jsonl',load(p/'valid.jsonl'))}
    assert paths['valid']==manifest['files']['valid']
    dump(out/'manifest.json',dict(sources=manifest['sources'],files=paths,
         parent=file_digest(p/'manifest.json'),matched=sources,generator=file_digest(Path(__file__))))
    dump(out/'freeze.json',dict(manifest=file_digest(out/'manifest.json'),tokenizer=read(p/'freeze.json')['tokenizer'],
         audit=audit,levels=Counter(x['level'] for x in group)))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('storage','assets'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    build(a.storage,a.assets)
