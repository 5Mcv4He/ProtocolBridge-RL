"""Evaluate a frozen adapter on external source measurements. MLX only, no training."""
from pathlib import Path
import json,sys,time
import mlx.core as mx
from research.phase_t1.fit import create,identity
from research.phase_t2.agent import logp,pack,action_ids
from research.phase_vii.learn import tokens,sha


def run(out,plan):
    tic=time.monotonic()
    name=plan['parent']
    data=out.parent/'pins.json'
    assert sha(data)==plan['input']
    source=out.parent.parent/name
    size='15'
    cfg=json.loads((source/'result.json').read_bytes())
    model=Path('.local/t0/storage/models/qwen-coder-15-q4')
    assert sha(model/'model.safetensors')==cfg['weights']==identity(size)['files']['model.safetensors']['sha256']
    adapter=source/'final' if cfg['trained'] else None
    if adapter:
        assert sha(adapter/'adapters.safetensors')==cfg['adapter']==plan['adapter']
    net,tok,_=create(model,size,cfg['config']['seed'],adapter)
    mx.set_cache_limit(48*1024**2)
    net.eval()
    corpus=json.loads(data.read_bytes())
    ids=action_ids(tok,'AB')
    old=out.parent.parent/plan['corpus']
    assert sha(old)==cfg['config']['sha']
    seen={tuple(tokens(tok,r['text'])) for r in json.loads(old.read_bytes())['train'].get(cfg['config']['arm'],[])}
    scores={}
    total=0
    for mode,rows in corpus['test'].items():
        preds=[]
        for i in range(0,len(rows),4):
            x=[tokens(tok,r['text']) for r in rows[i:i+4]]
            assert all(tuple(p) not in seen for p in x)
            preds+=logp(net,pack(x,ids)).tolist()
            total+=sum(map(len,x))
        scores[mode]=preds
        print(mode,sum(int(a<b)==r['truth'] for (a,b),r in zip(preds,rows,strict=True)),len(rows),flush=True)
    with (out/'result.json').open('x') as f:
        json.dump(dict(plan=plan,logp=scores,tokens=total,seconds=time.monotonic()-tic),f,allow_nan=False)


if __name__=='__main__':
    run(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_text()))
