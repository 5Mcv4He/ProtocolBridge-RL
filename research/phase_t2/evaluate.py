"""One greedy delivery per case, in a fresh process. Recheck all model and dataset identities."""
from collections import Counter,defaultdict
from pathlib import Path
import json,sys,time
from research.phase_t0.audit import file_digest as sha
from .queue import read,write

def adapter(root,t1,source):
    if source=='base':return None
    if source.startswith('t1-'):
        _,arm,seed=source.split('-')
        suffix='-retry' if arm=='neutral' and seed=='21' else ''
        p=t1/'runs'/f'r2-{arm}-{seed}{suffix}/model/step-0288'
        import csv
        row=next(x for x in csv.DictReader(open('experiments/phase-t1/checkpoints.csv'))
                 if x['run']==p.parent.parent.name and x['step']=='288')
        assert sha(p/'adapters.safetensors')==row['adapters']
    else:
        d=root/'runs'/source
        receipt=read(d/'done.json')
        assert receipt['result']==sha(d/'model/result.json')
        p=d/'model'/('step-%04d'%receipt['job']['step'] if receipt['job']['module']=='fit' else 'final')
    assert sha(p/'adapters.safetensors')==read(p/'state.json')['adapters']
    return p

def measures(rows):
    by=defaultdict(dict)
    for x in rows:by[x['group'],x['side']][x['form']]=x
    def ok(x):return int(x['reward']==1)
    def metric(seq):
        a=list(seq)
        return [sum(a),len(a)]
    result={f:metric(ok(x) for x in rows if x['form']==f)for f in sorted(set(x['form']for x in rows))}
    for level in ('known','transfer','all'):
        groups=[(v,by[g,1])for (g,k),v in by.items() if k==0 and 'paired'in v
                and level in ('all',v['paired']['level'])]
        if not groups:continue
        for f in ['paired','foreign','rewrite','words','blind','gap','design']:
            result[level+'-'+f]=metric(ok(a[f])*ok(b[f])for a,b in groups)
        result[level+'-matched']=metric(ok(a['paired'])*ok(b['paired']) for a,b in groups
            if abs(a['paired']['edit']-b['paired']['edit'])<=2 and abs(a['paired']['cost']-b['paired']['cost'])<=8)
        for label,forms in [('multi',['paired','foreign','local']),('equiv',['paired','rewrite']),
                            ('wordstable',['paired','words'])]:
            result[level+'-'+label]=metric(all(ok(v[f])for f in forms)for pair in groups for v in pair)
    return result

def run(root,assets,t1,model,out,j):
    from .panel import grade,load,TRAIN,emulate
    from research.phase_t1.fit import system,identity
    from research.phase_t1.score import run_batch
    from research.phase_t1.native import assess
    import mlx.core as mx
    from mlx_lm import load as llm
    out.mkdir()
    panel=j['panel']
    data=root/'v2'/(panel+'.jsonl')
    assert sha(data)==read(data.parent/'manifest.json')[data.name]
    src=adapter(root,t1,j['source'])
    policy=sha(src/'adapters.safetensors')if src else 'base'
    if panel=='locked':
        assert j['policy']==policy
        write(root/('opened-'+j['source']+'.json'),dict(policy=policy,data=sha(data)))
    items=load(data)
    if j.get('native'):
        assert sha(root/'native.jsonl')==j['native']
        items+=load(root/'native.jsonl')
    ident=identity(j['size'])
    assert sha(model/'model.safetensors')==ident['files']['model.safetensors']['sha256']
    assert sha(model/'tokenizer.json')==ident['tokenizer_sha256']
    mx.set_memory_limit(int(3*1024**3));mx.set_cache_limit(96*1024**2)
    net,tok=llm(str(model),adapter_path=str(src) if src else None)
    net.eval()
    cases=[]
    elapsed=grading=prompt_n=gen_n=0
    with (out/'cases.jsonl').open('x') as fp:
        for i in range(0,len(items),12):
            batch=items[i:i+12]
            p=[tok.apply_chat_template(system(x['prompt']),tokenize=True,add_generation_prompt=True,
                                        return_dict=False)for x in batch]
            outs,t=run_batch(net,tok,p,96)
            elapsed+=t
            prompt_n+=sum(map(len,p))
            for x,(ids,stop) in zip(batch,outs,strict=True):
                text=tok.decode(ids[:-1] if stop=='stop' else ids)
                start=time.monotonic()
                native=x['form']=='native'
                g=(assess if native else grade)(x,text,assets/'icarus')
                grading+=time.monotonic()-start
                gen_n+=len(ids)
                row={k:x[k]for k in ('group','side','form','object','contract','edit')}
                row.update(g,level='native' if native else 'known' if x['object']in TRAIN else 'transfer',
                         output=text,length=len(ids),stop=stop,cost=x['errors'])
                if g['reward'] is not None and not native:
                    row['function']=''.join(map(str,map(int,emulate(x['object'],text))))
                fp.write(json.dumps(row)+'\n')
                cases.append(row)
    write(out/'result.json',dict(n=len(cases),policy=policy,metrics=measures(cases),
          passed=sum(x['reward']==1 for x in cases),invalid=sum(x['reward'] is None for x in cases),
          prompt_tokens=prompt_n,generated=gen_n,generation=elapsed,verification=grading,
          peak=mx.get_peak_memory(),cases=sha(out/'cases.jsonl')))

def job(source,size='15',panel='dev',**kw):
    return dict(name=panel+'-'+source,module='evaluate',size=size,source=source,panel=panel,
                deps=[]if source=='base' or source.startswith('t1-') else [source],**kw)

if __name__=='__main__':
    run(*map(Path,sys.argv[1:6]),json.loads(sys.argv[6]))
