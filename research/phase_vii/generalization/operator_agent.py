"""One public probe then one choice. The policy sees no grades or unchosen measurements."""
import json
import time
from pathlib import Path
import sys
import mlx.core as mx
from research.phase_t1.fit import create,identity
from research.phase_t2.agent import action_ids,pack,logp
from research.phase_vii.learn import sha,tokens
from research.phase_vi.assets import pin
from research.phase_vii.generalization.interaction import action,measurement,scenarios


def run(out,cfg):
    tick=time.monotonic()
    model=Path('.local/t0/storage/models/qwen-coder-15-q4')
    weights=identity('15')['files']['model.safetensors']['sha256']
    assert sha(model/'model.safetensors')==weights and cfg['code']==sha(Path(__file__))
    root=out.parent
    assert sha(root/cfg['panel'])==cfg['digest']
    panel=json.loads((root/cfg['panel']).read_bytes())
    parent=root/cfg['parent']
    prev=json.loads((parent/'result.json').read_bytes())
    assert cfg['adapter']==prev['adapter']==sha(parent/'final/adapters.safetensors')
    assert sha(root/cfg['train'])==prev['config']['sha']
    net,tok,_=create(model,'15',prev['config']['seed'],parent/'final')
    mx.set_cache_limit(48*1024**2)
    net.eval()
    labels=action_ids(tok,'AB')
    data=json.loads((root/cfg['train']).read_bytes())
    trained={tuple(tokens(tok,r['text'])) for r in data['train'][prev['config']['arm']]}
    cache={}
    cost=0
    def decide(texts):
        nonlocal cost
        fresh=sorted(set(texts)-cache.keys())
        for i in range(0,len(fresh),4):
            batch=fresh[i:i+4]
            ids=[tokens(tok,t) for t in batch]
            cost+=sum(map(len,ids))
            scores=logp(net,pack(ids,labels)).tolist()
            for t,p,v in zip(batch,ids,scores,strict=True):
                cache[t]=(v,int(v[0]<v[1]),tuple(p) in trained)
        return [cache[t] for t in texts]
    queue=list(scenarios(panel))
    first=[action(panel[r['idx']],r) for r in queue]
    selected=decide(first)
    print('probes',len(first),len(cache),flush=True)
    second=[measurement(panel[r['idx']],r,s[1]) for r,s in zip(queue,selected,strict=True)]
    answers=decide(second)
    records=[dict(request=t[1],reply=a[1],probe=t[0],patch=a[0],shown=pin(x),feedback=pin(y),
                  seen=t[2] or a[2]) for t,a,x,y in zip(selected,answers,first,second,strict=True)]
    with (out/'result.json').open('x') as f:
        json.dump(dict(config=cfg,weights=weights,evaluation_tokens=cost,unique=len(cache),
                       decisions=records,seconds=time.monotonic()-tick,peak=mx.get_peak_memory()),f,allow_nan=False)


if __name__=='__main__':
    run(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_bytes()))
