"""Intervene on the predictive value of starting code, without changing target order."""
import argparse
from pathlib import Path
from transformers import AutoTokenizer
from research.phase_t0.audit import load,dump,file_digest
from research.phase_t0.data import write_rows
from .build import TRAIN,assignment
from .counterfactual import replace
from .fit import read
from .freeze import keys,conflicts
from .verify import grade,emulate,oracle
from .plan import Plan

DRAFTS={
 'fifo':['push & full & pop','push & ~pop','push | replay','push & locked'],
 'irq':['pending | evt','pending & ~ack','pending | fault','enable & evt'],
 'apb':['sel & access','write & ready','sel & ready','access & strobe'],
 'dma':['active & last_row','ready & tail','abort | cancel','active & ready'],
 'scan':['host & host_bit','shift & shifted','test_en & shifted','old & ~host'],
 'burst':['owned & beat','last_word & valid','owned & cancel','beat & err'],
}


def build(storage,assets):
    panel=storage/'data/panel-v1'
    out=storage/'data/r2-v1'
    out.mkdir()
    tok=AutoTokenizer.from_pretrained(assets/'models/qwen-coder-15-q4',local_files_only=True)
    original=list(load(panel/'train.jsonl'))
    altered=[replace(x,assignment(x['object'],DRAFTS[x['object']][i%2]),'neutral')
             for i,x in enumerate(original)]
    dev=list(load(panel/'dev.jsonl'))
    extra=[]
    for n in TRAIN:
        programs=[assignment(n,x) for x in DRAFTS[n]]
        assert len({emulate(n,x) for x in programs})==4
        assert all(emulate(n,x)!=oracle(n,i) for x in programs for i in range(32))
        for j,src in enumerate(programs[2:]):
            for x in dev:
                if x['object']==n and x['level'] in ('G1','G3'):
                    extra.append(dict(replace(x,src,f'orthogonal-{j}'),level='new-'+x['level']))
    assert len(extra)==48
    held=dev+extra+list(load(storage/'data/r1-v1/dev.jsonl'))
    held+=list(load(panel/'valid.jsonl'))+list(load(panel/'final.jsonl'))
    assert [x['answer'] for x in altered]==[x['answer'] for x in original]
    for x in altered+extra:
        assert grade(x,x['initial'],assets/'icarus')['reward']==0
        assert grade(x,x['answer'],assets/'icarus')['reward']==1
    for group in [altered,original]:
        checks=conflicts([keys(tok,x) for x in group],[dict(keys(tok,x),level=x['level']) for x in held])
        for k in ('prompt','normalized','input_tokens','label','normalized_label','text','initial','initial_behavior'):
            assert not checks[k],(k,checks[k])
    files={k:write_rows(out/(k+'.jsonl'),g) for k,g in
           [('neutral',altered),('dev',extra),('valid',load(panel/'valid.jsonl'))]}
    dump(out/'manifest.json',dict(files=files,sources=read(panel/'manifest.json')['sources'],
                                   origin=file_digest(panel/'manifest.json')))
    dump(out/'freeze.json',dict(manifest=file_digest(out/'manifest.json'),
                                tokenizer=read(panel/'freeze.json')['tokenizer']))


def program(storage,assets,seed):
    p=Plan(storage,assets,'R2 common starts vs canonical at 1 and 3 passes')
    primary=p.data
    pair=storage/'data/r1-v1'
    extra=storage/'data/r2-v1'
    for d in (pair,extra):
        for path in d.iterdir():
            p.pin(path)
    for arm in ('canonical','neutral'):
        train=primary/'train.jsonl' if arm=='canonical' else extra/'neutral.jsonl'
        name=f'r2-{arm}-{seed}'
        base=storage/'runs'/f'canonical-15-{seed}'/'model/step-0096'
        resume=['--resume',base] if arm=='canonical' and seed!=21 else []
        p.job(name,'fit','15',['--train',train,'--valid',primary/'valid.jsonl','--seed',seed,
                '--order-seed',21,'--epochs',8,'--interval',96,'--stop',288,*resume])
        for step in (96,288):
            adapter=storage/'runs'/name/'model'/f'step-{step:04}'
            label=name+f'-s{step}'
            if arm=='canonical' and step==96:
                adapter=base
            else:
                p.score(label,'15',adapter,train)
                p.data=pair
                p.score(label+'-pairs','15',adapter,train,panels=['dev'])
            p.data=extra
            p.score(label+'-orth','15',adapter,train,panels=['dev'])
            p.data=primary
    return p


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('storage','assets'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    build(a.storage,a.assets)
    for k in [21,22,23]:
        program(a.storage,a.assets,k).save(a.storage/'plans'/f'r2-{k}.json')
