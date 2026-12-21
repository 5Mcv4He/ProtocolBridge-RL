"""Independent NumPy replay of clipped online Adam from private pre-update tensors."""
import argparse
import json
import math
from pathlib import Path
import numpy as np
from safetensors.numpy import load_file
from .receipts import sha,rows,read,l2,close


def replay(d):
    cfg=read(d/'config.json')
    history=rows(d/'groups.jsonl')
    before=load_file(d/'policy-0000.safetensors')
    lr=np.float32(cfg['lr'])
    m={k:np.zeros_like(x) for k,x in before.items()}
    v={k:x.copy() for k,x in m.items()}
    residuals=[]
    mismatch=[]
    moment_errors=[]
    transitions=[]
    for x in history:
        j=x['group']
        for c,res,err in zip(x['candidates'],x['token_error'],x['nll_error'],strict=True):
            assert len(c['tokens'])==len(res)
            assert abs(abs(sum(res)/len(res))-err)<1e-5
            residuals.extend(map(abs,res))
        if x['grad_l2'] is None:
            assert x['raw_sha'] is None and x['before']==x['after']
            continue
        path=d/f'gradient-{j:04}.safetensors'
        assert sha(path)==x['raw_sha']
        raw=load_file(path)
        norm=math.sqrt(sum(float(np.square(t.astype('float64')).sum())for t in raw.values()))
        close(norm,x['grad_l2'],1e-5)
        factor=np.float32(min(1.,cfg['clip']/max(x['grad_l2'],1e-12)))
        close(norm*float(factor),x['clipped_l2'],1e-5)
        after=load_file(d/f'policy-{j+1:04}.safetensors')
        assert before.keys()==raw.keys()==after.keys()
        pred={}
        for k,t in raw.items():
            g=t*factor
            m[k]=np.float32(.9)*m[k]+np.float32(.1)*g
            v[k]=np.float32(.999)*v[k]+np.float32(.001)*np.square(g)
            pred[k]=before[k]-lr*m[k]/(np.sqrt(v[k])+np.float32(1e-8))
        relative=l2(pred,after)/max(x['delta_l2'],1e-12)
        assert relative<.001,(j,relative)
        mismatch.append(relative)
        before=after
        transitions.append((j+1,x['step']))
        # Check until the next update in case several consecutive groups were uniform.
        for at in range(j+1,len(history)+1):
            if (d/f'group-{at:04}/optimizer.safetensors').is_file():
                opt=load_file(d/f'group-{at:04}/optimizer.safetensors')
                assert int(opt['step'])==x['step']
                for suffix,state in [('m',m),('v',v)]:
                    diff=max(float(np.max(np.abs(t-opt[k+'.'+suffix]))) for k,t in state.items())
                    assert diff<1e-5
                    moment_errors.append(diff)
            if at<len(history) and history[at]['grad_l2'] is not None:
                break
    assert len(transitions)==read(d/'result.json')['steps']
    return dict(steps=len(transitions),max_relative_step_error=max(mismatch,default=None),
                state_checks=len(moment_errors)//2,max_abs_moment_error=max(moment_errors,default=None),
                token_count=len(residuals),mean_abs_token_logp_error=float(np.mean(residuals)),
                p99_abs_token_logp_error=float(np.quantile(residuals,.99)),max_abs_token_logp_error=max(residuals))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('storage',type=Path)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--methods',nargs='+',default=['observe','strict','dense','mean'])
    a=p.parse_args()
    results={k:replay(a.storage/'runs'/('o1-'+k)/'model') for k in a.methods}
    with a.out.open('x') as stream:
        json.dump(results,stream,indent=2)
    print(results)
