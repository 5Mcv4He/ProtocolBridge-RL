"""Rescore every formal action and replay cached sampling from selected immutable adapters."""
import argparse
from collections import Counter
from pathlib import Path
from research.phase_t0.audit import dump
from .receipts import sha,read,rows
from .verify import grade


METHODS=('observe','strict','dense','mean')


def rescore(storage,assets):
    train=storage/'data/panel-v1/train.jsonl'
    data=rows(train)
    evidence={}
    for method in METHODS:
        d=storage/'runs'/('o1-'+method)/'model'
        assert read(d/'config.json')['train']==sha(train)
        assert sha(d/'groups.jsonl')==read(d/'result.json')['groups_hash']
        counts=Counter()
        for group in rows(d/'groups.jsonl'):
            task=data[group['position']]
            assert task['id']==group['task'] and task['contract']==group['contract']
            for x in group['candidates']:
                result=grade(task,x['output'],assets/'icarus')
                assert not result['timeout']
                for k,v in result.items():
                    if k!='seconds':
                        assert v==x[k],(method,group['group'],k)
                counts[x['category']]+=1
        assert sum(counts.values())==768
        evidence[method]=counts
    return evidence


def replay(storage,assets):
    import mlx.core as mx
    from mlx_lm.models.cache import make_prompt_cache
    from .fit import create,system,identity
    model=assets/'models/qwen-coder-15-q4'
    assert sha(model/'model.safetensors')==identity('15')['files']['model.safetensors']['sha256']
    net,tok,_=create(model,'15',47)
    net.eval()
    train=rows(storage/'data/panel-v1/train.jsonl')
    summary={}
    for method in METHODS:
        d=storage/'runs'/('o1-'+method)/'model'
        cfg=read(d/'config.json')
        groups=rows(d/'groups.jsonl')
        assert len(groups)==192 and cfg['temperature']==1
        index={sha(f):f for f in d.glob('policy-*.safetensors')}
        # Include the largest cached vs padded teacher-forcing discrepancy in each arm.
        largest=max(range(192),key=lambda i:max(abs(z) for g in groups[i]['token_error']for z in g))
        hardest=max(range(192),key=lambda i:groups[i]['grad_l2'] or 0)
        tests=sorted({0,1,47,48,95,96,143,144,191,largest,hardest})
        count=0
        residual=0.
        for j in tests:
            g=groups[j]
            net.load_weights(str(index[g['before']]),strict=False)
            mx.eval(net.trainable_parameters())
            mx.random.seed(cfg['seed']*1000+j)
            t=tok.apply_chat_template(system(train[g['position']]['prompt']),tokenize=True,
                                      add_generation_prompt=True,return_dict=False)
            assert t==g['prompt']
            cache=make_prompt_cache(net)
            x=mx.array([t]*4)
            outputs=g['candidates']
            for i in range(max(len(c['tokens'])for c in outputs)):
                logits=net(x,cache=cache)[:,-1,:].astype(mx.float32)
                x=mx.random.categorical(logits,axis=-1)[:,None]
                # Independently compute the selected log probabilities with centered logits.
                z=logits-logits.max(axis=-1,keepdims=True)
                lp=mx.take_along_axis(z,x,axis=-1)-mx.log(mx.exp(z).sum(axis=-1,keepdims=True))
                mx.eval(x,lp)
                for c,token,prob in zip(outputs,x.tolist(),lp.tolist(),strict=True):
                    if i>=len(c['tokens']):
                        continue
                    assert c['tokens'][i]==token[0],(method,j,i)
                    residual=max(residual,abs(c['behavior'][i]-prob[0]))
                    count+=1
            for c in outputs:
                assert c['stopped']==(c['tokens'][-1]in tok.eos_token_ids)
                assert tok.decode(c['tokens'][:-1] if c['stopped'] else c['tokens'])==c['output']
            mx.clear_cache()
        assert residual<1e-4
        summary[method]=dict(groups=tests,samples=len(tests)*4,tokens=count,logp_max=residual)
        print(method,summary[method],flush=True)
    return summary


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['rescore','replay'])
    for k in ('storage','assets','out'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    assert not a.out.exists()
    report=(replay if a.stage=='replay' else rescore)(a.storage,a.assets)
    dump(a.out,report)
    print(report)
