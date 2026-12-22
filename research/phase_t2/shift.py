"""Development probes only. Perturb naming or wording, hold the actual RTL obligation fixed."""
import json,sys,re,time
from pathlib import Path
from .panel import CATALOG,rule,bits,load,save,grade
from .evaluate import adapter
from .queue import read,write,sha

def wording(n,i):
    _,_,title,opts=CATALOG[n]
    def rephrase(sentence):
        s=re.sub(r'^Ignore (\w+)\.',r'The value of \1 has no effect.',sentence)
        s=re.sub(r'^Require (\w+)\.',r'Only allow operation when \1 is asserted.',s)
        for a,b in [('a pop','a pop'),('wins over','takes precedence over'),('blocks','prevents'),
            ('wins a collision','has priority on simultaneous writes'),('Only finish','Complete only'),
            ('Reset clears','Reset zeros'),('Only a write updates','An update requires a write'),
            ('No room when full','A full FIFO cannot take another item'),
            ('A pop makes room even when full','Even at capacity, pop frees a place immediately'),
            ('Pulse on every row','Signal completion at each row boundary'),
            ('additional unconditional set','further unconditional set'),
            ('No other paths','There are no alternative completion conditions'),
            ('No orphan cleanup','Unowned tags never require cleanup')]:
            s=s.replace(a,b)
        return s
    return title+' '+' '.join(rephrase(v[k])for v,k in zip(opts,bits(i)))

def change(s,m):
    return re.sub(r'\b[A-Za-z_]\w*\b',lambda x:m.get(x[0],x[0]),s)

def cases(root):
    rows=load(root/'v2/dev.jsonl')
    for x in rows:
        if x['form']!='paired':continue
        n=x['object'];i=x['index'];prompt=x['prompt']
        pins=CATALOG[n][0].split()
        m={a:'signal_'+str(k)for k,a in enumerate(pins)}
        for mode,text in [('original',prompt),('wording',prompt.replace(rule(n,i),wording(n,i))),
                          ('alias',change(prompt,m)),('repeat',prompt)]:
            yield x,mode,text,m

def normalize(raw,mode,m):
    if mode!='alias':return raw
    # Avoid accepting stale original identifiers that are illegal in the renamed circuit.
    if set(re.findall(r'\b[A-Za-z_]\w*\b',raw))&m.keys():return ''
    return change(raw,{v:k for k,v in m.items()})

def run(root,t1,tools,src,size,d):
    from research.phase_t1.fit import system,identity
    from research.phase_t1.score import run_batch
    from mlx_lm import load as llm
    import mlx.core as mx
    d.mkdir()
    model=tools/'models'/('qwen-coder-'+size+'-q4')
    policy=adapter(root,t1,src)
    assert sha(model/'model.safetensors')==identity(size)['files']['model.safetensors']['sha256']
    mx.set_memory_limit(3*1024**3);mx.set_cache_limit(96*1024**2)
    net,tok=llm(str(model),adapter_path=str(policy));net.eval()
    batch=list(cases(root))
    rows=[]
    elapsed=0
    for k in range(0,len(batch),12):
        group=batch[k:k+12]
        ids=[tok.apply_chat_template(system(p),return_dict=False,tokenize=True,add_generation_prompt=True)for _,_,p,_ in group]
        output,t=run_batch(net,tok,ids,96)
        elapsed+=t
        for (x,mode,p,m),(tokens,stop)in zip(group,output):
            raw=tok.decode(tokens[:-1] if stop=='stop'else tokens)
            prog=normalize(raw,mode,m)
            v=grade(x,prog,tools/'icarus')
            rows.append(dict(group=x['group'],side=x['side'],contract=x['contract'],mode=mode,prompt=p,
                             output=raw,reward=v['reward'],length=len(tokens)))
    save(d/'cases.jsonl',rows)
    write(d/'result.json',dict(policy=sha(policy/'adapters.safetensors'),source=src,size=size,
          cases=sha(d/'cases.jsonl'),seconds=elapsed,peak=mx.get_peak_memory()))

if __name__=='__main__':run(*map(Path,sys.argv[1:4]),*sys.argv[4:6],Path(sys.argv[6]))
