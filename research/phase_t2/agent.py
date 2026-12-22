"""Constrained two-action diagnosis. Optimize only model actions, never tool messages."""
import json,random,sys,time
from pathlib import Path
import mlx.core as mx
import mlx.nn as nn
from .learn import init,digest,apply,checkpoint,advantage,logistic
from .evaluate import adapter
from .queue import sha,read,write
from .panel import load,save
from .rubric import version as hashlib_text
from .lab import intro,follow,query,adjudicate,bonus

def action_ids(tok,alphabet):
    ids=[tok.encode(k,add_special_tokens=False) for k in alphabet]
    assert all(len(x)==1 for x in ids)
    return [x[0]for x in ids]

def encode(tok,rows):
    return [tok.apply_chat_template([dict(role='system',content='Select one permitted action letter.'),
          dict(role='user',content=intro(x))],tokenize=True,return_dict=False,
          add_generation_prompt=True)for x in rows]

def pack(prompts,ids):
    counts=[len(p)for p in prompts]
    width=max(counts)
    assert width<=512
    return mx.array([p+[0]*(width-len(p)) for p in prompts]),mx.array(counts)-1,mx.array(ids)

def logp(net,inputs):
    t,last,ids=inputs
    hidden=net.model(t)[mx.arange(t.shape[0]),last,:]
    head=net.model.embed_tokens.as_linear if net.args.tie_word_embeddings else net.lm_head
    a=head(hidden)[:,ids].astype(mx.float32)
    return a-mx.logsumexp(a,axis=-1,keepdims=True)

def pick(lp,actions):
    return mx.take_along_axis(lp,mx.array(actions)[:,None],axis=1)[:,0]

def objective(net,p,q,first,second,w):
    # Right padding comes strictly after selected logits. Two explicit action positions.
    return -mx.mean((pick(logp(net,p),first)+pick(logp(net,q),second))*mx.array(w))

def teacher(net,p,q,first,second,mode,ref,wrong):
    u,v=logp(net,p),logp(net,q)
    chosen=pick(u,first)+pick(v,second)
    if mode=='teacher':return -chosen.mean()
    # Rejected trajectory elected a non-discriminating test. Compare first actions.
    # Second action preferences share the informative test and exactly the same observation.
    a=pick(u,first)-pick(u,wrong)
    b=pick(v,second)-pick(v,[1-k for k in second])
    if mode=='reference':return mx.stack([a,b])
    return logistic(mx.stack([a,b])-mx.array(ref),.2,1).mean()

def second_prompt(tok,p,letter,v):
    return p+[letter]+tok.encode(follow(v),add_special_tokens=False)

def train(root,assets,out,j,net,tok,opt,cfg):
    rows=load(root/'lab-train.jsonl')
    rng=random.Random(47)
    picks=list(range(0,len(rows),2))
    rng.shuffle(picks)
    order=[i+rng.randrange(2) for i in picks[:j['count']]]
    assert len(order)==j['count']
    first=action_ids(tok,'WXYZ')
    second=action_ids(tok,'AB')
    mode=j['method']
    taught=mode in ('teacher','dpo')
    cache=[]
    if taught:
        for idx in order:
            x=rows[idx]
            i=next(i for i,(a,b)in enumerate(x['predictions'])if a!=b)
            bad=next(k for k in range(4)if k!=i)
            obs=query(x,i,assets/'icarus')
            p=encode(tok,[x])[0]
            q=second_prompt(tok,p,first[i],obs['value'])
            args=pack([p],first),pack([q],second),[i],[x['hidden']]
            ref=teacher(net,*args,'reference',None,[bad]).tolist() if mode=='dpo' else None
            cache.append((p,q,i,obs,bad,ref))
    start=time.monotonic()
    fn=nn.value_and_grad(net,teacher if taught else objective)
    events=total=labels=passed=info=0
    policy=digest(net.trainable_parameters())
    with (out/'steps.jsonl').open('x')as fp:
        for h,idx in enumerate(order):
            x=rows[idx]
            entry=dict(position=idx,before=policy,after=policy,delta_l2=0,
                       version=[hashlib_text(v)for v in x['rtl']],step=int(opt.step.item()))
            if taught:
                p,q,i,obs,bad,ref=cache[h]
                loss,g=fn(net,pack([p],first),pack([q],second),[i],[x['hidden']],mode,ref,[bad])
                entry.update(p=p,q=q,first=i,second=x['hidden'],obs=obs,wrong=bad,ref=ref)
                total+=len(p)+len(q)
                labels+=2
            else:
                t=time.monotonic()
                mx.random.seed(100000*j['seed']+h)
                p=encode(tok,[x])[0]
                u=pack([p]*4,first)
                lp=logp(net,u)
                a=mx.random.categorical(lp,axis=-1).tolist()
                obs=[query(x,i,assets/'icarus')for i in a]
                views=[o['value']if mode!='silent' else '?' for o in obs]
                q=[second_prompt(tok,p,first[i],v)for i,v in zip(a,views)]
                v=pack(q,second)
                lq=logp(net,v)
                b=mx.random.categorical(lq,axis=-1).tolist()
                verdicts=[adjudicate(x,o,k)for o,k in zip(obs,b)]
                values=[bonus(z,mode)for z in verdicts]
                w=advantage(values)
                old=[pick(lp,a).tolist(),pick(lq,b).tolist()]
                entry.update(p=p,q=q,first=a,second=b,obs=obs,visible=views,judgments=verdicts,
                    token_ids=[[first[i],second[k]] for i,k in zip(a,b)],logp=old,values=values,
                    advantages=w,mask=[[len(p)-1,len(m)-1]for m in q],stop='diagnosis',elapsed=time.monotonic()-t)
                events+=4
                total+=4*len(p)+sum(map(len,q))
                passed+=sum(z['strict']for z in verdicts)
                info+=sum(z['informative']for z in verdicts)
                g=None
                if len(set(values))>1:
                    loss,g=fn(net,u,v,a,b,w)
                    expected=-sum((m+n)*k for m,n,k in zip(*old,w))/4
                    entry['objective_error']=abs(loss.item()-expected)
                    assert entry['objective_error']<1e-5
                    labels+=2*sum(k!=0 for k in w)
            if g is not None:
                entry.update(apply(net,opt,g,4.),loss=loss.item())
                policy=entry['after']
            fp.write(json.dumps(entry)+'\n');fp.flush()
            mx.clear_cache()
    updates=int(opt.step.item())
    checkpoint(out/'final',net,opt,cfg,dict(step=updates))
    return dict(episodes=events,passed=passed,informative=info,tokens=total,answers=labels,
                samples=2*events,steps=updates,end=policy,seconds=time.monotonic()-start,
                log=sha(out/'steps.jsonl'))

def evaluate(root,assets,out,j,net,tok):
    rows=load(root/('lab-'+j['panel']+'.jsonl'))
    first=action_ids(tok,'WXYZ')
    second=action_ids(tok,'AB')
    results=[]
    # Same selected public query, paired no-information, shuffled and genuine observations.
    for idx in range(0,len(rows),8):
        part=rows[idx:idx+8]
        p=encode(tok,part)
        one=[s+tok.encode('\nGuess the version A or B:',add_special_tokens=False)for s in p]
        start=time.monotonic()
        guesses=mx.argmax(logp(net,pack(one,second)),axis=-1).tolist()
        cost=(time.monotonic()-start)/len(part)
        start=time.monotonic()
        a=mx.argmax(logp(net,pack(p,first)),axis=-1).tolist()
        assert a[::2]==a[1::2]
        pre=(time.monotonic()-start)/len(part)
        start=time.monotonic()
        obs=[query(x,i,assets/'icarus')for x,i in zip(part,a)]
        test=(time.monotonic()-start)/len(part)
        for mode in ('single','silent','real','swapped'):
            views=[{'real':o['value'],'silent':'?','swapped':obs[l^1]['value'],'single':None}[mode] for l,o in enumerate(obs)]
            q=[second_prompt(tok,s,first[i],v if v is not None else '?') for s,i,v in zip(p,a,views)]
            start=time.monotonic()
            b=guesses if mode=='single' else mx.argmax(logp(net,pack(q,second)),axis=-1).tolist()
            sec=cost if mode=='single' else pre+test+(time.monotonic()-start)/len(part)
            for m,(x,i,k,o)in enumerate(zip(part,a,b,obs)):
                unit=mode=='single'
                z=adjudicate(x,None if unit else o,k)
                results.append(dict(id=x['id'],mode=mode,object=x['object'],level=x['level'],
                    first=None if unit else i,second=k,observation=views[m],actual=None if unit else o,
                    inputs=len(one[m])if unit else len(p[m])+len(q[m]),generated=1 if unit else 2,
                    calls=0 if unit else 1,seconds=sec,**z))
    save(out/'cases.jsonl',results)
    return dict(n=len(rows),scores={mode:sum(r['strict']for r in results if r['mode']==mode)
                for mode in ('single','silent','real','swapped')},cases=sha(out/'cases.jsonl'))

def run(root,assets,t1,model,out,j):
    out.mkdir()
    phase=j['panel']
    assert sha(root/('lab-'+phase+'.jsonl'))==j['data']
    net,tok,cfg,opt,initial=init(root,t1,model,j)
    if phase=='locked':
        assert j['policy']==initial
        write(root/('lab-opened-'+j['source']+'.json'),dict(policy=initial,data=j['data']))
    before=digest(net.trainable_parameters())
    runner=train
    if j.get('method')=='balanced':
        from .balanced import train as runner
    stats=runner(root,assets,out,j,net,tok,opt,cfg)if phase=='train' else evaluate(root,assets,out,j,net,tok)
    write(out/'result.json',dict(stats,start=initial,before=before,peak=mx.get_peak_memory()))

if __name__=='__main__':run(*map(Path,sys.argv[1:6]),json.loads(sys.argv[6]))
