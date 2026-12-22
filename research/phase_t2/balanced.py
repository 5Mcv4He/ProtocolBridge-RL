"""Diagnostic intervention. Train both physical versions at each identical first observation."""
import random,time,json
from .panel import load
from .queue import sha,plan,write,read
from .experiments import lab

def train(root,assets,out,j,net,tok,opt,cfg):
    import mlx.core as mx
    import mlx.nn as nn
    from .agent import action_ids,encode,pack,pick,logp,second_prompt,query,apply,digest,checkpoint
    rows=load(root/'lab-train.jsonl')
    order=list(range(0,len(rows),2))
    random.Random(47).shuffle(order)
    first=action_ids(tok,'WXYZ');second=action_ids(tok,'AB')
    def loss(net,p,q,i):
        return -pick(logp(net,p),[i]).mean()-pick(logp(net,q),[0,1]).mean()
    fn=nn.value_and_grad(net,loss)
    total=0
    start=time.monotonic()
    with (out/'steps.jsonl').open('x')as fp:
        for idx in order:
            x,y=rows[idx:idx+2]
            assert x['hidden']==0 and y['hidden']==1 and x['contract']==y['contract']
            i=next(k for k,(a,b) in enumerate(x['predictions'])if a!=b)
            p,u=encode(tok,[x,y])
            assert p==u
            o=[query(row,i,assets/'icarus')for row in [x,y]]
            q=[second_prompt(tok,p,first[i],v['value'])for v in o]
            assert o[0]['value']!=o[1]['value'] and len(q[0])==len(q[1])
            val,g=fn(net,pack([p],first),pack(q,second),i)
            stats=apply(net,opt,g,4.)
            fp.write(json.dumps(dict(stats,position=idx,first=i,p=p,q=q,obs=o,second=[0,1],loss=val.item()))+'\n')
            total+=len(p)+sum(map(len,q))
    checkpoint(out/'final',net,opt,cfg,dict(step=len(order)))
    return dict(episodes=0,demonstrations=2*len(order),tokens=total,answers=3*len(order),samples=0,
                steps=len(order),end=digest(net.trainable_parameters()),seconds=time.monotonic()-start,
                log=sha(out/'steps.jsonl'))

def schedule(root):
    doc=read(root/'mined-roster.json')
    jobs=[]
    for i in [21,22,23]:
        src=f'pair{i}'
        for method in ('balanced','warm'):
            name='lab-'+method+str(i)
            j=lab(root,src,'train')
            j.update(name=name,seed=i,method='terminal'if method=='warm'else method,count=32)
            jobs.extend([j,lab(root,name)])
            doc['agents'].append(name)
            src=name
    plan(root,'balance',jobs)
    write(root/'agent-roster.json',doc)

if __name__=='__main__':
    from pathlib import Path
    import sys
    schedule(Path(sys.argv[1]))
