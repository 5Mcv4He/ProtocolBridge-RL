"""Evaluate an immutable panel in a new process. No prompt material from the oracle."""
import argparse
from collections import Counter
import json
from pathlib import Path
import time

import mlx.core as mx
from mlx_lm import load
from mlx_lm.generate import BatchGenerator
from research.phase_t0.audit import file_digest, load as rows, dump
from research.phase_t0.train import answer_loss
from .fit import read, identity, system, encode_row
from .verify import grade


def run_batch(net,tok,inputs,limit):
    generator=BatchGenerator(net,stop_tokens=[[t] for t in tok.eos_token_ids],
                             prefill_batch_size=2,completion_batch_size=4,prefill_step_size=256)
    start=time.monotonic()
    ids=generator.insert(inputs,[limit]*len(inputs))
    result={k:[] for k in ids}
    stops={}
    try:
        while batch:=generator.next_generated():
            for r in batch:
                result[r.uid].append(int(r.token))
                if r.finish_reason:
                    stops[r.uid]=r.finish_reason
    finally:
        generator.close()
    wall=time.monotonic()-start
    assert len(stops)==len(inputs)
    return [(result[k],stops[k]) for k in ids],wall


def score(a):
    d=a.data
    receipt=read(d/'freeze.json')
    assert receipt['manifest']==file_digest(d/'manifest.json')
    manifest=read(d/'manifest.json')
    assert receipt['tokenizer']==file_digest(a.model/'tokenizer.json')
    for module,sha in manifest['sources'].items():
        assert file_digest(Path(__file__).with_name(module+'.py'))==sha
    assert file_digest(a.model/'model.safetensors')==identity(a.size)['files']['model.safetensors']['sha256']
    panels=a.panels
    if 'final' in panels:
        assert panels==['final'] and a.release
        permitted=read(a.release)['candidates']
        assert a.name in permitted
        key=file_digest(a.adapter/'adapters.safetensors') if a.adapter else 'base'
        assert permitted[a.name]==[a.size,key,receipt['manifest']]
        # Exclusive panel opening receipt. Interrupted trials require separate review.
        with (a.release.parent/(a.name+'.opened')).open('x') as stream:
            stream.write(json.dumps(dict(name=a.name,policy=key,time=time.time())))
    selection=[]
    for name in panels:
        source=d/(name+'.jsonl')
        assert file_digest(source)==manifest['files'][name]
        selection.extend(rows(source))
    mx.set_memory_limit(int(3.5*1024**3))
    mx.set_cache_limit(128*1024**2)
    net,tok=load(str(a.model),adapter_path=str(a.adapter) if a.adapter else None,
                 tokenizer_config={'trust_remote_code':False})
    net.eval()
    a.out.mkdir(parents=True,exist_ok=False)
    baseline=identity(a.size)
    if a.adapter:
        state=read(a.adapter/'state.json')
        assert file_digest(a.adapter/'adapters.safetensors')==state['adapters']
        validation=list(rows(d/'valid.jsonl'))
        assert file_digest(d/'valid.jsonl')==manifest['files']['valid']
        measured=sum(answer_loss(net,*encode_row(tok,x)).item() for x in validation)/len(validation)
        assert abs(measured-state['valid'])<1e-4,(measured,state)
        dump(a.out/'reload.json',dict(adapter=state['adapters'],step=state['step'],
                                      expected=state['valid'],measured=measured))
    history={x['answer'].strip() for f in a.training for x in rows(f)}
    dump(a.out/'setup.json',dict(model=baseline,receipt=receipt['manifest'],panels=panels,
         source=file_digest(Path(__file__)),greedy=True,limit=96,attempts=1,
         train=[file_digest(f) for f in a.training]))
    outcomes=Counter()
    elapsed=generated=grading=0
    with (a.out/'cases.jsonl').open('x') as log:
        for first in range(0,len(selection),12):
            group=selection[first:first+12]
            inputs=[tok.apply_chat_template(system(x['prompt']),tokenize=True,add_generation_prompt=True,
                                            return_dict=False) for x in group]
            outputs,w=run_batch(net,tok,inputs,96)
            elapsed+=w
            for x,(tokens,stop) in zip(group,outputs,strict=True):
                if stop=='stop':
                    assert tokens[-1] in tok.eos_token_ids
                content=tok.decode(tokens[:-1] if stop=='stop' else tokens)
                assessment=grade(x,content,a.prefix)
                generated+=len(tokens)
                grading+=assessment['seconds']
                outcomes[assessment['category']]+=1
                record=dict(id=x['id'],contract=x['contract'],level=x['level'],object=x['object'],
                            output=content,tokens=tokens,stop=stop,match_training=content.strip() in history,
                            batch_first=first,batch_seconds=w,**assessment)
                log.write(json.dumps(record)+'\n')
                log.flush()
            mx.clear_cache()
            print(first+len(group),dict(outcomes),flush=True)
    assert sum(outcomes.values())==len(selection)
    dump(a.out/'result.json',dict(counts=outcomes,generation_seconds=elapsed,
        generated_tokens=generated,output_tps=generated/elapsed,verifier_seconds=grading,
        peak=mx.get_peak_memory(),cases=file_digest(a.out/'cases.jsonl')))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('model','data','out','prefix'):
        p.add_argument('--'+name,required=True,type=Path)
    p.add_argument('--size',required=True,choices=['05','15','3'])
    p.add_argument('--adapter',type=Path)
    p.add_argument('--training',nargs='*',type=Path,default=[])
    p.add_argument('--panels',nargs='+',choices=['memory','dev','final'],default=['memory','dev'])
    p.add_argument('--name')
    p.add_argument('--release',type=Path)
    score(p.parse_args())
