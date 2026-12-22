"""Offline DPO with a frozen log-probability cache; on-policy group REINFORCE."""
from pathlib import Path
import json,math,random,sys,time,hashlib
import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_flatten
from research.phase_t1.fit import create,encode_row,identity,checkpoint,update,system
from research.phase_t1.online import batch,losses,sample,objective
from .panel import load,grade,save
from .evaluate import adapter
from .queue import sha,read,write

def init(root,t1,model,j):
    path=adapter(root,t1,j['source'])
    assert sha(model/'model.safetensors')==identity(j['size'])['files']['model.safetensors']['sha256']
    net,tok,cfg=create(model,j['size'],j['seed'],path)
    net.eval()
    return net,tok,cfg,optim.Adam(learning_rate=j['lr']),sha(path/'adapters.safetensors')

def digest(tree):
    import numpy as np
    h=hashlib.sha256()
    for k,v in sorted(tree_flatten(tree)):
        h.update(k.encode());h.update(np.array(v).tobytes())
    return h.hexdigest()

def apply(net,opt,g,clip):
    stats=update(net,opt,g,clip)
    return dict(stats,gradient=digest(g),after=digest(net.trainable_parameters()))

def paired(tok,x):
    assert x['prompt']==x['task']['prompt'] and x['positive']['reward']==1 and x['negative']['reward']==0
    a,k=encode_row(tok,dict(prompt=x['prompt'],answer=x['chosen']))
    b,m=encode_row(tok,dict(prompt=x['prompt'],answer=x['rejected']))
    assert k==m and a[:k]==b[:k] and a[k:]!=b[m:] and a[-1]==b[-1]==151645
    return a[:k],[dict(tokens=t[k:]) for t in (a,b)]

def summed(net,data):
    return -losses(net,data,True)[1].sum(axis=-1)

def logistic(margin,beta,sign):
    return mx.logaddexp(mx.array(0.),-beta*sign*margin)

def dpo(net,data,ref,beta,sign):
    logp=summed(net,data)-ref
    return logistic(logp[0]-logp[1],beta,sign)

def chosen(net,data):
    return losses(net,data)[0]

def offline(root,out,j,net,tok,opt):
    folder=root/j.get('pool','preferences')
    assert sha(folder/'receipt.json')==j['receipt']
    receipt=read(folder/'receipt.json')
    def data(part):
        f=folder/(part+'.jsonl')
        assert sha(f)==receipt['hashes'][f.name]
        return load(f)
    dataset=data('train')
    valid=data('valid')
    ids=list(range(0,384,2))
    assert len({dataset[i]['prompt']for i in ids})==192
    random.Random(47).shuffle(ids)
    ids=ids[:j['count']]
    source=[dataset[i]for i in ids]
    assert all(x['origin'] in ('opposite_rule','strict21_rollout') for x in source+valid[::2])
    assert not {x['prompt']for x in source}&{x['prompt']for x in valid}
    data=[paired(tok,x)for x in source+valid]
    start=time.monotonic()
    ref=[summed(net,batch(p,t)).tolist()for p,t in data]
    n=len(ids)
    write(out/'reference.json',dict(ids=ids,values=ref,hashes=receipt['hashes'],source=digest(net.trainable_parameters())))
    ref_seconds=time.monotonic()-start
    is_sft=j['method']=='chosen'
    fn=nn.value_and_grad(net,chosen if is_sft else dpo)
    total=labels=0
    net.train()
    start=time.monotonic()
    with (out/'steps.jsonl').open('x')as fp:
        for i,(p,t)in enumerate(data[:n]):
            sign=-1 if j['method']=='reverse' else 1
            args=batch(p,t[:1] if is_sft else t)
            extra=[] if is_sft else [mx.array(ref[i]),j['beta'],sign]
            loss,g=fn(net,args,*extra)
            value=loss.item()
            if i==0 and not is_sft:assert abs(value-math.log(2))<1e-5
            stats=apply(net,opt,g,j['clip'])
            length=[len(x['tokens'])for x in t][:1 if is_sft else 2]
            total+=len(p)*len(length)+sum(length)
            labels+=sum(length)
            fp.write(json.dumps(dict(stats,i=ids[i],loss=value,labels=length,prompt=len(p)))+'\n')
    seconds=time.monotonic()-start
    net.eval()
    scores=[]
    for i,(p,t) in enumerate(data):
        a,b=summed(net,batch(p,t)).tolist()
        r,s=ref[i]
        scores.append(dict(split='fit' if i<n else 'validation',before=[r,s],after=[a,b],
            lengths=[len(x['tokens'])for x in t],margin=(a-r)-(b-s)))
    save(out/'margins.jsonl',scores)
    return dict(seconds=seconds,tokens=total,answers=labels,ref_seconds=ref_seconds,
           ref_tokens=sum(2*len(p)+sum(len(x['tokens'])for x in t)for p,t in data),
           preference_wins=[sum(x['margin']>0 for x in g)for g in [scores[:n],scores[n:]]],
           pairs=n,validation=len(valid))

def advantage(values):
    return [(v-sum(values)/len(values))*len(values)/(len(values)-1) for v in values]

def online(root,assets,out,j,net,tok,opt):
    rows=load(root/'v2/paired.jsonl')
    order=list(range(len(rows)))
    random.Random(47).shuffle(order)
    fn=nn.value_and_grad(net,objective)
    policy=digest(net.trainable_parameters())
    total=generated=used=updates=0
    start=time.monotonic()
    net.eval()
    with (out/'steps.jsonl').open('x')as fp:
        for i,idx in enumerate(order[:j['count']]):
            x=rows[idx]
            p=tok.apply_chat_template(system(x['prompt']),tokenize=True,add_generation_prompt=True,return_dict=False)
            t=time.monotonic()
            candidates=sample(net,tok,p,47000+i)
            gen=time.monotonic()-t
            values=[]
            for c in candidates:
                c.update(grade(x,c['output'],assets/'icarus'))
                v=float(c['reward'] or 0)
                if j['method']=='dense' and c['reward'] is not None:
                    v=.5*v+.25*(1-c['errors']/c['total'])+.25*(1-c['boundary_errors']/c['boundary'])
                values.append(v)
                total+=len(p)+len(c['tokens'])
                generated+=len(c['tokens'])
            a=advantage(values)
            args=batch(p,candidates)
            m,z=losses(net,args,True)
            nll=m.tolist()
            diff=[]
            for k,c in enumerate(candidates):
                c['train_logp']=[-u for u in z[k,:len(c['tokens'])].tolist()]
                c['delta']=[u-v for u,v in zip(c['train_logp'],c['behavior'],strict=True)]
                diff.append(sum(c['delta'])/len(c['delta']))
                if i%16==0:
                    c['single_logp']=[-u for u in losses(net,batch(p,[c]),True)[1][0].tolist()]
            assert max(map(abs,diff))<.08
            record=dict(before=policy,after=policy,group=i,position=idx,contract=x['contract'],prompt=p,
                candidates=candidates,values=values,adv=a,nll=nll,gen=gen,step=updates,delta_l2=0)
            if len(set(values))>1:
                loss,g=fn(net,args,mx.array(a),4)
                expect=sum(y*v for y,v in zip(a,nll))/4
                assert abs(loss.item()-expect)<1e-5
                record.update(apply(net,opt,g,j['clip']),loss=loss.item())
                used+=sum(len(c['tokens'])for c,y in zip(candidates,a)if y)
                policy=record['after']
                updates+=1
            record['seconds']=time.monotonic()-t
            fp.write(json.dumps(record)+'\n');fp.flush()
            mx.clear_cache()
    return dict(seconds=time.monotonic()-start,tokens=total,answers=used,generated=generated,samples=j['count']*4)

def run(root,assets,t1,model,out,j):
    out.mkdir()
    net,tok,cfg,opt,initial=init(root,t1,model,j)
    before=digest(net.trainable_parameters())
    if j['method']in ('chosen','dpo','reverse'):
        results=offline(root,out,j,net,tok,opt)
    else:
        results=online(root,assets,out,j,net,tok,opt)
    steps=load(out/'steps.jsonl')
    changed=sum(x['delta_l2']>0 for x in steps)
    assert opt.step.item()==changed and steps[-1]['after']==digest(net.trainable_parameters())
    checkpoint(out/'final',net,opt,cfg,dict(step=changed))
    write(out/'result.json',dict(results,start=initial,before=before,end=steps[-1]['after'],
            steps=changed,peak=mx.get_peak_memory(),log=sha(out/'steps.jsonl')))

if __name__=='__main__':run(*map(Path,sys.argv[1:6]),json.loads(sys.argv[6]))
