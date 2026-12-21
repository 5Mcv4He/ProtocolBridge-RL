"""On-policy control repair, full categorical actions. No clipping of probability ratios."""
import argparse
import json
import math
from pathlib import Path
import random
import time

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_flatten
from mlx_lm.models.cache import make_prompt_cache

from research.phase_t0.audit import file_digest, dump, load as rows
from research.phase_t0.train import answer_loss
from .fit import create, encode_row, identity, checkpoint, update, system, read
from .verify import grade


def sample(net,tok,prompt,seed,limit=80):
    mx.random.seed(seed)
    cache=make_prompt_cache(net)
    x=mx.array([prompt]*4)
    tokens=[[] for _ in range(4)]
    behavior=[[] for _ in range(4)]
    finished=set()
    for _ in range(limit):
        logits=net(x,cache=cache)[:,-1,:].astype(mx.float32)
        x=mx.random.categorical(logits,axis=-1)[:,None]
        lp=mx.take_along_axis(logits,x,axis=-1)-mx.logsumexp(logits,axis=-1,keepdims=True)
        mx.eval(x,lp)
        for k,(action,logp) in enumerate(zip(x.tolist(),lp.tolist(),strict=True)):
            if k in finished:
                continue
            tokens[k].append(action[0])
            behavior[k].append(logp[0])
            if action[0] in tok.eos_token_ids:
                finished.add(k)
        if len(finished)==4:
            break
    return [dict(tokens=t,behavior=l,stopped=i in finished,
                 output=tok.decode(t[:-1] if i in finished else t))
            for i,(t,l) in enumerate(zip(tokens,behavior,strict=True))]


def rewards(candidates,method):
    values=[]
    for x in candidates:
        if x['reward'] is None:
            values.append(None)
        elif method=='dense':
            values.append(.5*x['reward']+.25*(1-x['errors']/x['total'])+
                          .25*(1-x['boundary_errors']/x['boundary']))
        else:
            values.append(float(x['reward']))
    valid=[v for v in values if v is not None]
    adv=[]
    for v in values:
        if v is None or len(valid)<2:
            adv.append(None)
        elif method=='mean':
            adv.append(v-sum(valid)/len(valid))
        else:
            adv.append(v-(sum(valid)-v)/(len(valid)-1))
    return values,adv


def batch(prompt,candidates):
    length=max(len(x['tokens']) for x in candidates)
    b=len(prompt)
    padded=[prompt+x['tokens']+[0]*(length-len(x['tokens'])) for x in candidates]
    mask=mx.array([[i<len(x['tokens']) for i in range(length)] for x in candidates])
    return mx.array(padded),mask,b


def losses(net,data,per_token=False):
    t,mask,b=data
    hidden=net.model(t[:,:-1])[:,b-1:,:]
    head=net.model.embed_tokens.as_linear if net.args.tie_word_embeddings else net.lm_head
    scores=head(hidden).astype(mx.float32)
    ce=nn.losses.cross_entropy(scores,t[:,b:])
    per_position=mx.where(mask,ce,0)
    mean=per_position.sum(axis=-1)/mask.sum(axis=-1)
    return (mean,per_position) if per_token else mean


def objective(net,data,advantages,count):
    return (losses(net,data)*advantages).sum()/count


def snapshot(folder,net,n):
    path=folder/f'policy-{n:04}.safetensors'
    mx.save_safetensors(str(path),dict(tree_flatten(net.trainable_parameters())))
    return file_digest(path)


def train(a):
    a.out.mkdir(parents=True,exist_ok=False)
    specs=identity(a.size)
    assert file_digest(a.model/'model.safetensors')==specs['files']['model.safetensors']['sha256']
    assert file_digest(a.adapter/'adapters.safetensors')==read(a.adapter/'state.json')['adapters']
    net,tok,cfg=create(a.model,a.size,a.seed,a.adapter)
    samples=list(rows(a.train))
    valid=[encode_row(tok,x) for x in rows(a.valid)]
    order=list(range(len(samples)))
    random.Random(a.seed).shuffle(order)
    assert len(order)>=a.groups and len({x['id'] for x in samples})==len(samples)
    opt=optim.Adam(learning_rate=a.lr)
    gradfn=nn.value_and_grad(net,objective)
    policy=snapshot(a.out,net,0)
    assert policy==file_digest(a.adapter/'adapters.safetensors')
    dump(a.out/'config.json',dict(model=specs,initial=policy,method=a.method,order=order[:a.groups],
         source=file_digest(Path(__file__)),engine=file_digest(Path(__file__).with_name('fit.py')),
         train=file_digest(a.train),valid=file_digest(a.valid),seed=a.seed,temperature=1,group_size=4,
         lr=a.lr,clip=1,limit=80,objective='mean answer NLL per generated sequence, valid-only',
         lora=cfg))
    def save(n):
        net.eval()
        value=sum(answer_loss(net,*x).item() for x in valid)/len(valid)
        checkpoint(a.out/f'group-{n:04}',net,opt,cfg,dict(step=int(opt.step.item()),valid=value,group=n))
        assert read(a.out/f'group-{n:04}/state.json')['adapters']==policy
    save(0)
    nonzero=total=generated=used=0
    start=time.monotonic()
    with (a.out/'groups.jsonl').open('x') as log:
        for j,i in enumerate(order[:a.groups]):
            tic=time.monotonic()
            row=samples[i]
            net.eval()
            prompt=tok.apply_chat_template(system(row['prompt']),tokenize=True,
                                           add_generation_prompt=True,return_dict=False)
            candidates=sample(net,tok,prompt,1000*a.seed+j)
            gen=time.monotonic()-tic
            for c in candidates:
                c.update(grade(row,c['output'],a.prefix))
                assert not c['timeout']
            values,adv=rewards(candidates,a.method)
            count=sum(v is not None for v in values)
            eligible=count>1 and len(set(values)-{None})>1
            receipt=dict(group=j,position=i,task=row['id'],contract=row['contract'],before=policy,
                         prompt=prompt,candidates=candidates,values=values,advantages=adv,valid=count,
                         eligible=eligible,generation_seconds=gen,grade_seconds=sum(c['seconds']for c in candidates))
            dump(a.out/f'samples-{j:04}.json',receipt)
            data=batch(prompt,candidates)
            means,positions=losses(net,data,per_token=True)
            mx.eval(means,positions)
            nll=means.tolist()
            residuals=[[e+lp for e,lp in zip(t[:len(c['behavior'])],c['behavior'],strict=True)]
                       for t,c in zip(positions.tolist(),candidates,strict=True)]
            assert all(math.isfinite(v) for seq in residuals for v in seq)
            errors=[abs(n+sum(c['behavior'])/len(c['tokens'])) for n,c in zip(nll,candidates,strict=True)]
            assert max(errors)<.08,(j,errors)
            weights=mx.array([v or 0. for v in adv])
            expected=sum((v or 0.)*n for v,n in zip(adv,nll,strict=True))/max(count,1)
            stats=dict(step=int(opt.step.item()),grad_l2=None,clipped_l2=None,delta_l2=0.)
            loss=None
            size=sum(len(c['tokens']) for c in candidates)
            generated+=size
            total+=len(prompt)*4+size
            raw_sha=None
            if eligible and a.method!='observe':
                net.train()
                loss,g=gradfn(net,data,weights,count)
                mx.eval(loss,g)
                loss=loss.item()
                assert abs(loss-expected)<1e-4 and math.isfinite(loss)
                # Save actual pre-clipping tensors privately, before touching the optimizer.
                path=a.out/f'gradient-{j:04}.safetensors'
                mx.save_safetensors(str(path),dict(tree_flatten(g)))
                raw_sha=file_digest(path)
                stats=update(net,opt,g,1.)
                policy=snapshot(a.out,net,j+1)
                assert (stats['delta_l2']>0)==(policy!=receipt['before'])
                nonzero+=int(stats['delta_l2']>0)
                used+=sum(len(c['tokens']) for c,v in zip(candidates,adv) if v)
            output=dict(receipt,**stats,raw_sha=raw_sha,after=policy,loss=loss,observed_objective=expected,
                        nll=nll,nll_error=errors,token_error=residuals,generated=size,seconds=time.monotonic()-tic)
            log.write(json.dumps(output)+'\n')
            log.flush()
            if (j+1)%48==0 or j+1==a.groups:
                save(j+1)
            if j%8==0:
                print(j+1,'groups',nonzero,'updates',values,flush=True)
            mx.clear_cache()
    dump(a.out/'result.json',dict(method=a.method,groups=a.groups,samples=a.groups*4,nonzero=nonzero,
         steps=int(opt.step.item()),peak=mx.get_peak_memory(),rollout_tokens=total,
         generation_tokens=generated,gradient_tokens=used,seconds=time.monotonic()-start,
         final=policy,groups_hash=file_digest(a.out/'groups.jsonl')))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('model','adapter','train','valid','prefix','out'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--method',required=True,choices=['observe','strict','dense','mean'])
    p.add_argument('--groups',type=int,default=192)
    p.add_argument('--seed',type=int,default=47)
    p.add_argument('--size',choices=['15'],required=True)
    p.add_argument('--lr',type=float,default=1e-5)
    train(p.parse_args())
