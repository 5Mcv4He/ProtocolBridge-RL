"""Audit local experiment ledger in a fresh process. No accelerator or network."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import random
import numpy as np
from safetensors.numpy import load_file


def read(path):
    return json.loads(path.read_text())


def rows(path):
    with path.open() as f:
        return [json.loads(line) for line in f]


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def l2(before,after):
    assert before.keys()==after.keys()
    return math.sqrt(sum(float(np.sum(np.square(v.astype('float64')-before[k]))) for k,v in after.items()))


def close(a,b,tol=1e-6):
    assert math.isclose(a,b,rel_tol=tol,abs_tol=1e-7),(a,b)


def checkpoint(folder,lr):
    state=read(folder/'state.json')
    for k in ('optimizer','adapters'):
        assert sha(folder/(k+'.safetensors'))==state[k]
    opt=load_file(folder/'optimizer.safetensors')
    assert state['step']==int(opt['step'])
    close(float(opt['learning_rate']),lr)
    w=load_file(folder/'adapters.safetensors')
    assert len(w)==32 and all(k.endswith(('lora_a','lora_b')) and np.isfinite(v).all() for k,v in w.items())
    if state['step']:
        assert len(opt)==2*len(w)+2
        assert all(np.isfinite(v).all() for v in opt.values())
        assert all((opt[k+'.v']>=0).all() for k in w)
    assert math.isfinite(state['valid'])
    return state,w


def sft(d,args):
    cfg=read(d/'config.json')
    r=read(d/'result.json')
    train=Path(args[args.index('--train')+1])
    valid=Path(args[args.index('--valid')+1])
    assert cfg['training']==sha(train) and cfg['validation']==sha(valid)
    expected=[]
    rng=random.Random(cfg['order_seed'])
    n=len(rows(train))
    for _ in range(cfg['epochs']):
        indices=list(range(n))
        if cfg['order']=='shuffle':
            rng.shuffle(indices)
        expected.extend(indices)
    assert read(d/'order.json')==expected
    steps=rows(d/'steps.jsonl')
    assert len(steps)==r['steps']
    assert [x['step'] for x in steps]==list(range(r['offset']+1,r['offset']+1+r['steps']))
    assert all(x['loss']>=0 and math.isfinite(x['loss']) and 0<x['answers']<x['tokens']
               and x['grad_l2']==x['clipped_l2'] and math.isfinite(x['grad_l2']) and x['seconds']>0 for x in steps)
    for key in ('tokens','answers'):
        assert r[key]==sum(x[key] for x in steps)
    assert r['nonzero']==sum(x['delta_l2']>0 for x in steps)
    checks=[]
    for path in sorted(d.glob('step-*')):
        state,w=checkpoint(path,cfg['lr'])
        assert sum(v.size for v in w.values())==cfg['trainable']
        assert state['step']==int(path.name.split('-')[-1])
        if not checks:
            start=w
            assert state['step']==r['offset']
            for origin in ['--resume','--warm']:
                if origin in args:
                    src=read(Path(args[args.index(origin)+1])/'state.json')
                    assert src['adapters']==state['adapters']
                    if origin=='--resume':
                        assert src==state
        checks.append(dict(state,from_start=l2(start,w)))
    assert checks[-1]['step']==steps[-1]['step']
    assert checks[-1]['from_start']>0 and r['nonzero']>0
    return checks


def evaluate(d,args):
    result=read(d/'result.json')
    setup=read(d/'setup.json')
    assert sha(d/'cases.jsonl')==result['cases']
    cases=rows(d/'cases.jsonl')
    panel=Path(args[args.index('--data')+1])
    manifest=read(panel/'manifest.json')
    assert setup['receipt']==sha(panel/'manifest.json')
    inputs=[]
    for split in setup['panels']:
        file=panel/(split+'.jsonl')
        assert sha(file)==manifest['files'][split]
        inputs.extend(rows(file))
    assert [x['id'] for x in cases]==[x['id'] for x in inputs]
    assert len(cases)==len({x['id'] for x in cases})
    assert Counter(x['category']for x in cases)==result['counts']
    assert sum(len(x['tokens']) for x in cases)==result['generated_tokens']
    close(sum(x['seconds'] for x in cases),result['verifier_seconds'])
    close(sum(x['batch_seconds'] for i,x in enumerate(cases) if i==x['batch_first']),result['generation_seconds'])
    if '--adapter' in args:
        reload=read(d/'reload.json')
        src=Path(args[args.index('--adapter')+1])
        assert sha(src/'adapters.safetensors')==reload['adapter']
        assert read(src/'state.json')['valid']==reload['expected']
        assert abs(reload['measured']-reload['expected'])<1e-4
    for x,y in zip(cases,inputs,strict=True):
        assert x['contract']==y['contract'] and x['object']==y['object']
        assert x['delivered']==bool(x['output'].strip())
        assert len(x['tokens'])<=setup['limit']
        if x['executable']:
            assert x['compiled'] and x['syntax'] and 0<=x['errors']<=x['total']
            assert x['reward']==int(x['errors']==0)
            assert 0<=x['boundary_errors']<=min(x['errors'],x['boundary'])
            if x['new_errors'] is not None:
                assert x['errors']==x['original']-x['eliminated']+x['new_errors']
        else:
            assert x['reward'] is None
    return len(cases)


def online(d,args):
    cfg=read(d/'config.json')
    result=read(d/'result.json')
    train=Path(args[args.index('--train')+1])
    assert sha(train)==cfg['train']
    samples=rows(train)
    groups=rows(d/'groups.jsonl')
    assert result['groups_hash']==sha(d/'groups.jsonl')
    assert len(groups)==result['groups']==len(cfg['order'])
    idx=list(range(len(samples)))
    random.Random(cfg['seed']).shuffle(idx)
    assert cfg['order']==idx[:len(groups)]
    state,w=checkpoint(d/'group-0000',cfg['lr'])
    policy=cfg['initial']
    assert policy==state['adapters']==sha(d/'policy-0000.safetensors')
    assert policy==sha(Path(args[args.index('--adapter')+1])/'adapters.safetensors')
    steps=used=generated=total=0
    for j,g in enumerate(groups):
        assert g['group']==j and g['position']==idx[j] and g['before']==policy
        assert g['task']==samples[idx[j]]['id']
        assert all(g[k]==v for k,v in read(d/f'samples-{j:04}.json').items())
        vals=[]
        assert len(g['candidates'])==4
        for k,c in enumerate(g['candidates']):
            assert len(c['tokens'])==len(c['behavior'])>0
            assert all(p<=1e-5 and math.isfinite(p) for p in c['behavior'])
            generated+=len(c['tokens'])
            total+=len(c['tokens'])+len(g['prompt'])
            error=abs(g['nll'][k]+sum(c['behavior'])/len(c['behavior']))
            close(g['nll_error'][k],error)
            assert error<.08
            v=c['reward']
            if v is not None:
                assert v==int(c['errors']==0)
                if cfg['method']=='dense':
                    v=.5*v+.5-.25*(c['errors']/c['total']+c['boundary_errors']/c['boundary'])
                close(v,g['values'][k])
            else:
                assert g['values'][k] is None
            vals.append(v)
        valid=[x for x in vals if x is not None]
        n=len(valid)
        assert n==g['valid'] and g['eligible']==(len(set(valid))>1)
        for k,v in enumerate(vals):
            if v is None or n<2:
                assert g['advantages'][k] is None
            else:
                peers=[x for i,x in enumerate(vals) if x is not None and (i!=k or cfg['method']=='mean')]
                close(v-sum(peers)/len(peers),g['advantages'][k])
        calc=sum(loss*(a or 0) for loss,a in zip(g['nll'],g['advantages'],strict=True))/max(n,1)
        close(g['observed_objective'],calc)
        if g['eligible'] and cfg['method']!='observe':
            assert abs(g['loss']-calc)<1e-4
            steps+=1
            path=d/f'policy-{j+1:04}.safetensors'
            nxt=load_file(path)
            close(l2(w,nxt),g['delta_l2'],1e-5)
            close(min(g['grad_l2'],1.),g['clipped_l2'],1e-5)
            w=nxt
            policy=sha(path)
            assert (policy!=g['before'])==(g['delta_l2']>0)
            used+=sum(len(c['tokens']) for c,v in zip(g['candidates'],g['advantages'],strict=True) if v)
        else:
            assert g['loss'] is None and g['grad_l2'] is None and g['delta_l2']==0
        assert policy==g['after'] and g['step']==steps
        if (j+1)%48==0 or j+1==len(groups):
            state,_=checkpoint(d/f'group-{j+1:04}',cfg['lr'])
            assert state['step']==steps and state['adapters']==policy
    assert result['nonzero']==sum(g['delta_l2']>0 for g in groups)
    assert (policy,steps,used,generated,total)==tuple(result[k] for k in
            ('final','steps','gradient_tokens','generation_tokens','rollout_tokens'))
    return steps


def audit(root):
    plans={sha(f):read(f) for f in (root/'plans').glob('*.json') if 'jobs' in read(f)}
    counts=Counter()
    for f in sorted((root/'runs').glob('*/done.json')):
        rec=read(f)
        path=f.parent
        job=rec['job']
        assert job['name']==path.name and job in plans[rec['plan']]['jobs']
        guard=read(path/'guard.json')
        assert guard['exit_code']==0 and guard['guard_stop'] is None
        assert guard['command'][-len(job['args'])-2:-2]==job['args']
        model=path/'model'
        assert sha(model/'result.json')==rec['result']
        kind=job['module']
        if kind in ('score','probe'):
            counts['cases']+=evaluate(model,job['args'])
        elif kind=='fit':
            sft(model,job['args'])
        elif kind=='online':
            counts['updates']+=online(model,job['args'])
        else:
            assert kind=='loss_audit'
        counts[kind]+=1
    print(dict(counts))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('storage',type=Path)
    audit(p.parse_args().storage)
