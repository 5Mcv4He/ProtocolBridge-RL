"""Single-device answer-only QLoRA and independent greedy RTL generation.
Launch from the separate T2 checkout with both source trees importable.
"""
import json
from pathlib import Path
import random
import sys
import time
import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from research.phase_t0.train import answer_loss
from research.phase_t1.fit import create,identity,update,checkpoint
from research.phase_t1.score import run_batch
from research.phase_vii.learn import sha


def system(text):
    return [dict(role='system',content='Return exactly one complete Verilog module. No prose or Markdown.'),
            dict(role='user',content=text)]


def encode_row(tok,row):
    prompt=system(row['prompt'])
    def ids(chat,assistant):
        return tok.apply_chat_template(chat,tokenize=True,return_dict=False,add_generation_prompt=assistant)
    start=ids(prompt,True)
    target=ids(prompt+[dict(role='assistant',content=row['answer'])],False)
    assert target[:len(start)]==start and target[-2:]==[151645,198]
    assert 151645 not in target[len(start):-2]
    return target[:-1],len(start)


def run(out,plan):
    start=time.monotonic()
    cfg=json.loads(plan.read_text())
    root=out.parent
    size=cfg['size']
    model=Path('.local/t0/storage/models/qwen-coder-'+size+'-q4')
    assert sha(Path(__file__))==cfg['code']
    assert sha(model/'model.safetensors')==identity(size)['files']['model.safetensors']['sha256']
    for name,signature in cfg['files'].items():
        assert sha(root/name)==signature
    train=json.loads((root/cfg['train']).read_text()).get(cfg['arm'],[])
    test=json.loads((root/cfg['test']).read_text())['test']
    init=cfg.get('start')
    adapter=root/init/'final' if init else None
    if adapter:
        assert sha(adapter/'adapters.safetensors')==cfg['adapter']
    net,tok,options=create(model,size,cfg['seed'],adapter)
    mx.set_cache_limit(48*1024**2)
    encoded=[encode_row(tok,x) for x in train]
    seen={tuple(x[:j]) for x,j in encoded}
    prompts=[tok.apply_chat_template(system(r['prompt']),tokenize=True,return_dict=False,
                              add_generation_prompt=True) for r in test]
    assert len(seen)==len(train) and not any(tuple(t) in seen for t in prompts)
    assert len(set(t['id'] for t in test))==len(test)
    result=dict(plan=cfg,weights=identity(size)['files']['model.safetensors']['sha256'],
        prompt=sum(map(len,prompts)),fit_prompt=sum(j for x,j in encoded),
        labels=sum(len(x)-j for x,j in encoded),steps=len(train),generated=0,rows=[])
    t0=time.monotonic()
    if train:
        opt=optim.Adam(learning_rate=cfg['lr'])
        net.train()
        fn=nn.value_and_grad(net,answer_loss)
        order=list(range(len(train)))
        random.Random(cfg['seed']).shuffle(order)
        with (out/'steps.ndjson').open('x') as log:
            for i in order:
                loss,grad=fn(net,*encoded[i])
                stats=update(net,opt,grad,1.)
                assert stats['delta_l2']>0
                print(json.dumps(dict(i=i,loss=loss.item(),**stats)),file=log,flush=True)
        checkpoint(out/'final',net,opt,options,dict(step=opt.step.item()))
        result['adapter']=sha(out/'final/adapters.safetensors')
    result['fit_seconds']=time.monotonic()-t0
    print('Evaluation',len(test),'longest',max(map(len,prompts)),flush=True)
    net.eval()
    tick=time.monotonic()
    with (out/'outputs.ndjson').open('x') as stream:
        for k in range(0,len(test),4):
            outputs,_=run_batch(net,tok,prompts[k:k+4],
                                cfg['max_tokens'] if k>=40 else cfg['short_tokens'])
            for row,(ids,stop) in zip(test[k:k+4],outputs,strict=True):
                if stop=='stop':
                    assert ids[-1] in tok.eos_token_ids
                text=tok.decode(ids[:-1] if stop=='stop' else ids)
                result['generated']+=len(ids)
                rec=dict(id=row['id'],tokens=len(ids),stop=stop,text=text)
                print(json.dumps(dict(rec,ids=ids)),file=stream,flush=True)
                result['rows'].append(rec)
            print(k+len(outputs),round(time.monotonic()-tick,1),flush=True)
    result.update(seconds=time.monotonic()-start,peak=mx.get_peak_memory())
    with (out/'result.json').open('x') as f:
        json.dump(result,f,allow_nan=False)


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]))
