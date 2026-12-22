"""Serial offline research jobs. Launch only trusted locally generated plans."""
import argparse,fcntl,hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path
from research.phase_t0.guard import GIB,snapshot
from research.phase_t0.audit import file_digest as sha

def read(f):return json.loads(f.read_text())

def write(f,d):
    with f.open('x') as fp:json.dump(d,fp,sort_keys=True,indent=1,allow_nan=False)

def plan(root,tag,jobs):
    assert len({j['name'] for j in jobs})==len(jobs)
    files=[root/'v2/manifest.json',Path(__file__)]
    for mod in {x['module']for x in jobs}|{'panel'}:
        files.append(Path(__file__).with_name(mod+'.py') if mod!='fit' else Path('research/phase_t1/fit.py'))
    write(root/'plans'/(tag+'.json'),dict(base='97aefd8c10475c7baac41b3d56fedeaf07d3ae09',
          pins={str(x.relative_to(Path.cwd()) if x.is_absolute() and x.is_relative_to(Path.cwd()) else x):sha(x) for x in files},jobs=jobs))

def fit(ROOT,tag,arm,seed=21,size='15',epochs=2):
    n=sum(1 for _ in open(ROOT/'v2'/(arm+'.jsonl')))
    return dict(name=tag,module='fit',size=size,seed=seed,arm=arm,epochs=epochs,step=n*epochs//2)

def run(root,assets,t1,tags):
    os.nice(12)
    os.environ.update(HF_HUB_OFFLINE='1',HF_HOME=str(root/'cache'),OMP_NUM_THREADS='1',
                      TOKENIZERS_PARALLELISM='false',OPENBLAS_NUM_THREADS='1')
    work=root/'runs'
    with (root/'lock').open('a') as lock,(root/'journal').open('a') as journal:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def log(state,**info):
            x=dict(time=time.time(),job=name,status=state,**info)
            print(json.dumps(x),file=journal,flush=True)
        base=snapshot(root)
        for tag in tags:
            path=root/'plans'/(tag+'.json')
            spec=read(path)
            stamp=sha(path)
            for job in spec['jobs']:
                name=job['name']
                assert name==Path(name).name
                d=work/name
                out=d/'model'
                done=d/'done.json'
                if done.exists():
                    rec=read(done)
                    assert rec['plan']==stamp and rec['job']==job and rec['result']==sha(out/'result.json')
                    continue
                if d.exists():raise RuntimeError(f'Inspect incomplete {name} before resuming')
                assert sha(path)==stamp and all(sha(Path(k))==v for k,v in spec['pins'].items())
                assert all(sha(root/'v2'/k)==v for k,v in read(root/'v2/manifest.json').items())
                for dep in job.get('deps',[]):
                    loc=work/dep
                    assert sha(loc/'model/result.json')==read(loc/'done.json')['result']
                sz=job['size']
                for i in range(121):
                    x=snapshot(root)
                    if (x['kernel_pressure'] in (1,2) and x['available']/GIB>={'05':2.7,'15':3.35,'3':4.4}[sz]
                        and x['response_seconds']<.3 and x['disk_free']>4.65*GIB and
                        shutil.disk_usage(Path.home()).free>4.65*GIB and x['swap']-base['swap']<.25*GIB):break
                    if not i%10:log('resource_wait',**{k:x[k]for k in ('available','kernel_pressure','swap','disk_free')})
                    time.sleep(30)
                else:raise SystemExit(2)
                mod=job['module']
                model=assets/'models'/('qwen-coder-'+sz+'-q4')
                if mod=='fit':
                    cmd=['research.phase_t1.fit','--model',model,'--size',sz,'--train',root/'v2'/(job['arm']+'.jsonl'),
                        '--valid',root/'v2/valid.jsonl','--seed',job['seed'],'--epochs',job['epochs'],
                        '--interval',job['step'],'--out',out]
                else:
                    assert mod in ('evaluate','learn','agent','collect')
                    cmd=['research.phase_t2.'+mod,root,assets,t1,model,out,json.dumps(job)]
                log('start',plan=stamp)
                result=subprocess.run(list(map(str,[sys.executable,'-m','research.phase_t0.guard','--out',d,
                        '--rss-gib',{'05':1.6,'15':2.7,'3':3.6}[sz],'--swap-growth-gib',.2,'--',
                        sys.executable,'-u','-m',*cmd])),stdout=subprocess.DEVNULL)
                guard=read(d/'guard.json')
                if result.returncode or guard['guard_stop'] or not (out/'result.json').exists():
                    log('abort',reason=guard['guard_stop'] or 'worker',code=result.returncode)
                    raise SystemExit(1)
                summary=read(out/'result.json')
                write(done,dict(plan=stamp,job=job,result=sha(out/'result.json')))
                log('done',wall=guard['seconds'],rss=guard['peak_rss'],summary=summary)

if __name__=='__main__':
    root,assets,t1=map(Path,sys.argv[1:4])
    run(root,assets,t1,sys.argv[4:])
