"""Entry point. Use a new local output folder and two read-only asset folders."""
from pathlib import Path
import argparse,os,subprocess,sys
from .queue import sha,read,write,run

def main():
    p=argparse.ArgumentParser()
    for arg in ('root','assets','t1'):p.add_argument(arg,type=Path)
    p.add_argument('stage',choices=['build','train','shift','mine','confirm','locked','export','status'])
    p.add_argument('target',type=Path,nargs='?')
    a=p.parse_args()
    root,assets,t1=a.root,a.assets,a.t1
    assert sys.flags.optimize==0 and len({x.resolve()for x in (root,assets,t1)})==3
    os.environ.update(HF_HOME=str(root/'cache'),HF_HUB_OFFLINE='1',TOKENIZERS_PARALLELISM='false',
                      OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    def call(mod,*args):
        subprocess.run([sys.executable,'-m','research.phase_t2.'+mod,*map(str,args)],check=True)
    def require(name):
        d=root/'runs'/name
        assert read(d/'done.json')['result']==sha(d/'model/result.json')
    if a.stage=='build':
        root.mkdir(parents=True)
        for d in ('runs','plans'): (root/d).mkdir()
        call('panel',root/'v2',t1,assets/'icarus')
        call('rubric',root,t1,assets)
        call('lab',root,assets,t1)
        call('schedule',root)
        call('experiments',root)
        call('extension',root)
        call('seal',root,'declare')
        call('ablate',root,assets)
    elif a.stage=='train':
        run(root,assets,t1,['first','sft','trials','methods','agents','extension-pinned','r2-pinned'])
    elif a.stage=='shift':
        for name in ('pair21','pair22','pair23','hybrid21','hybrid22','hybrid23','common21','common22','common23','t1-neutral-21'):
            require(name)
            d=root/'shift'/name
            if d.exists():
                assert read(d/'guard.json')['exit_code']==0
                assert sha(d/'model/cases.jsonl')==read(d/'model/result.json')['cases']
                continue
            from research.phase_t0.guard import snapshot,GIB
            x=snapshot(root)
            assert x['available']>3.35*GIB and x['disk_free']>4.65*GIB and x['kernel_pressure']in (1,2)
            subprocess.run(list(map(str,[sys.executable,'-m','research.phase_t0.guard','--out',d,'--rss-gib',2.7,
                 '--swap-growth-gib',.2,'--',sys.executable,'-m','research.phase_t2.shift',root,t1,assets,name,15,d/'model'])),check=True)
    elif a.stage=='mine':
        require('strict21')
        if not (root/'mined/receipt.json').exists():call('mined','prepare',root,assets)
        if not (root/'mined-roster.json').exists():call('mined','plan',root)
        if not (root/'agent-roster.json').exists():call('balanced',root)
        run(root,assets,t1,['mined','balance'])
    elif a.stage=='confirm':
        for tag in ('first','sft','trials','methods','agents','extension-pinned','r2-pinned','mined','balance'):
            for j in read(root/'plans'/(tag+'.json'))['jobs']:require(j['name'])
        call('seal',root,t1)
    elif a.stage=='locked':
        run(root,assets,t1,['sealed'])
    elif a.stage=='export':
        assert a.target
        for j in read(root/'plans/sealed.json')['jobs']:require(j['name'])
        call('audit',root,assets,a.target)
        call('supplement',root,assets,a.target)
        call('failures',root,a.target)
        call('recompute',a.target,root/'statistics.json')
    else:
        tags=[tag for tag in ('first','sft','trials','methods','agents','extension-pinned','r2-pinned',
                              'mined','balance','sealed') if (root/'plans'/(tag+'.json')).exists()]
        call('progress',root,*tags)

if __name__=='__main__':main()
