"""Out-of-process scoring for new panels based on pre-existing task families."""
import argparse
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import time

import mlx.core as mx
from mlx_lm import load
from research.phase_t0.audit import load as rows,dump,file_digest
from research.phase_t0.train import answer_loss
from research.phase_t0.error_surface import PINS,errors
from task_families.lin_service import logic
from task_families.stereo_ingress import check
from .fit import identity,read,system,encode_row
from .score import run_batch
from .repairs import PORTS,replay


@lru_cache(None)
def edge(task):
    return {i for i,b in enumerate(PINS) if not b[0] and b[2] and b[7] and b[8]
            and b[6]==(b[4] if PORTS[task].lag else b[3])}


def stereo(row,text,prefix):
    c=PORTS[row['contract']]
    key=c.name
    value=replay(c,text,prefix,'terminal')
    result=dict(reward=value,delivered=bool(text.strip()),syntax=value is not None,
                compiled=True if value is not None else None,executable=value is not None,
                total=len(PINS),errors=None,boundary_errors=None,eliminated=None,new_errors=None,
                timeout=False,category='invalid' if value is None else 'pass' if value else 'wrong')
    if value is not None:
        bad=errors(key,text)
        old=errors(key,row['initial'])
        assert int(not bad)==value
        result.update(errors=len(bad),boundary=len(edge(key)),boundary_errors=len(bad&edge(key)),
                      original=len(old),eliminated=len(old-bad),new_errors=len(bad-old))
    return result


def score(a):
    d=a.data
    manifest=read(d/'manifest.json')
    assert file_digest(a.model/'model.safetensors')==identity(a.size)['files']['model.safetensors']['sha256']
    assert file_digest(a.model/'tokenizer.json')==identity(a.size)['tokenizer_sha256']
    if a.panel=='dev':
        assert manifest['checker']==check.identity()
        grade=stereo
        limit=192
    else:
        from .native import assess as grade,version
        assert manifest['checker']==version()
        key=file_digest(a.adapter/'adapters.safetensors') if a.adapter else 'base'
        assert read(a.release)['candidates'][a.name]==[a.size,key,file_digest(d/'manifest.json')]
        with (a.release.parent/(a.name+'.opened')).open('x') as f:
            f.write(json.dumps(dict(name=a.name,policy=key,time=time.time())))
        limit=96
    path=d/(a.panel+'.jsonl')
    assert file_digest(path)==manifest['files'][a.panel]
    cases=list(rows(path))
    mx.set_memory_limit(int(3.5*1024**3))
    mx.set_cache_limit(128*1024**2)
    net,tok=load(str(a.model),adapter_path=str(a.adapter) if a.adapter else None,
                 tokenizer_config={'trust_remote_code':False})
    net.eval()
    a.out.mkdir(parents=True,exist_ok=False)
    if a.adapter:
        state=read(a.adapter/'state.json')
        assert file_digest(a.adapter/'adapters.safetensors')==state['adapters']
        valid=list(rows(a.valid))
        measured=sum(answer_loss(net,*encode_row(tok,x)).item() for x in valid)/len(valid)
        assert abs(measured-state['valid'])<1e-4
        dump(a.out/'reload.json',dict(adapter=state['adapters'],step=state['step'],
                                      expected=state['valid'],measured=measured))
    history={x['answer'].strip() for f in a.training for x in rows(f)}
    dump(a.out/'setup.json',dict(model=identity(a.size),receipt=file_digest(d/'manifest.json'),
         panels=[a.panel],source=file_digest(Path(__file__)),greedy=True,limit=limit,attempts=1,
         train=[file_digest(f) for f in a.training]))
    counts=Counter()
    elapsed=generated=grading=0
    with (a.out/'cases.jsonl').open('x') as log:
        for first in range(0,len(cases),12):
            group=cases[first:first+12]
            inputs=[tok.apply_chat_template(system(x['prompt']),tokenize=True,add_generation_prompt=True,
                                             return_dict=False) for x in group]
            outputs,w=run_batch(net,tok,inputs,limit)
            elapsed+=w
            for x,(tokens,stop) in zip(group,outputs,strict=True):
                if stop=='stop':
                    assert tokens[-1] in tok.eos_token_ids
                content=tok.decode(tokens[:-1] if stop=='stop' else tokens)
                start=time.monotonic()
                result=grade(x,content,a.prefix)
                result['seconds']=time.monotonic()-start
                generated+=len(tokens)
                grading+=result['seconds']
                counts[result['category']]+=1
                record=dict(id=x['id'],contract=x['contract'],level=x['level'],object=x['object'],
                            form=x['form'],output=content,tokens=tokens,stop=stop,
                            match_training=content.strip() in history,batch_first=first,batch_seconds=w,**result)
                log.write(json.dumps(record)+'\n')
                log.flush()
            mx.clear_cache()
            print(first+len(group),dict(counts),flush=True)
    assert sum(counts.values())==len(cases)
    dump(a.out/'result.json',dict(counts=dict(counts),generation_seconds=elapsed,generated_tokens=generated,
         output_tps=generated/elapsed,verifier_seconds=grading,peak=mx.get_peak_memory(),
         cases=file_digest(a.out/'cases.jsonl')))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ['data','model','prefix','out','adapter','valid','release']:
        p.add_argument('--'+k,type=Path,required=k in ('data','model','prefix','out'))
    p.add_argument('--training',type=Path,nargs='*',default=[])
    p.add_argument('--panel',choices=['dev','native'],required=True)
    p.add_argument('--size',required=True)
    p.add_argument('--name')
    score(p.parse_args())
