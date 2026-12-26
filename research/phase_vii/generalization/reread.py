"""Apply a previously frozen adapter on requested readout nodes without training."""
import sys
import json
import time
from pathlib import Path
import mlx.core as mx
from research.phase_t1.fit import create,identity
from research.phase_t2.agent import pack,logp,action_ids
from research.phase_vii.learn import sha,tokens


def run(out,cfg):
    t0=time.monotonic()
    size=cfg['size']
    root=out.parent
    old=(root.parent if cfg['original'] else root)/cfg['parent']
    recipe=json.loads((old/'result.json').read_text())
    model=Path('.local/t0/storage/models/qwen-coder-'+size+'-q4')
    weights=identity(size)['files']['model.safetensors']['sha256']
    assert weights==sha(model/'model.safetensors')==recipe['weights']
    adapter=old/'final'
    assert cfg['adapter']==sha(adapter/'adapters.safetensors')==recipe['adapter']
    assert sha(Path(__file__))==cfg['code']
    test=root/cfg['dataset']
    train=old.parent/cfg['train']
    assert sha(train)==recipe['config']['sha'] and sha(test)==cfg['sha']
    net,tok,_=create(model,size,recipe['config']['seed'],adapter)
    net.eval()
    mx.set_cache_limit(48*1024**2)
    labels=action_ids(tok,'AB')
    seen={tuple(tokens(tok,x['text'])) for x in json.loads(train.read_bytes())['train'][recipe['config']['arm']]}
    scores={}
    spent=0
    for key,rows in json.loads(test.read_bytes())['test'].items():
        if key not in cfg['eval']:
            continue
        vals=[]
        for i in range(0,len(rows),4):
            xs=[tokens(tok,x['text']) for x in rows[i:i+4]]
            assert all(tuple(x) not in seen for x in xs)
            spent+=sum(map(len,xs))
            vals+=logp(net,pack(xs,labels)).tolist()
        scores[key]=dict(logp=vals)
        print(key,sum(int(a<b)==x['truth'] for (a,b),x in zip(vals,rows,strict=True)),flush=True)
    with (out/'result.json').open('x') as f:
        json.dump(dict(config=cfg,scores=scores,evaluation_tokens=spent,weights=weights,
                       seconds=time.monotonic()-t0,peak=mx.get_peak_memory()),f,allow_nan=False)


if __name__=='__main__':
    run(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_bytes()))
