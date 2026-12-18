"""Compile per control versus per schedule. No reuse across source, tool process or task."""
from hashlib import sha256
from pathlib import Path
from time import monotonic
import json
import subprocess
from .generate import TASKS, controls, fingerprint, require, policy
from .oracle import material
from research.phase_ii.challenge import interpret

SCHEDULES=(931,826)
COMPARE=('reference','shift','policy','exchange','flush','priority')


def inputs(c, label, seeds=SCHEDULES):
    src=dict(controls(c))[label]
    require(not policy(src),'Unexpected source')
    runs=[material(c,seed) for seed in seeds]
    tb,_,n=runs[0]
    require(all(b==tb and m==n for b,_,m in runs),'Bench differs across schedules')
    require(len({x for _,x,_ in runs})==len(runs),'Repeated stimulus')
    return src,tb,n,[x for _,x,_ in runs]


def validate(c, label, result):
    src,tb,n,vectors=inputs(c,label)
    require(result['task']==c.key and result['case']==label and result['source']==fingerprint(src)
            and result['bench']==fingerprint(tb),'Control identity')
    builds=result['builds']
    require(len(builds)==(1 if result['reuse'] else len(vectors))
            and len(result['runs'])==len(vectors),'Missing calls')
    observed=[]
    for i,z in enumerate(result['runs']):
        b=builds[0 if result['reuse'] else i]
        require(b['exit']==z['exit']==0 and b['binary']==z['binary'] and
                z['vectors']==fingerprint(vectors[i]),'Stale execution')
        obs=z['observation']
        if label in ('reference','shift'):
            require(obs==dict(status='pass',observations=n),'Expected legal implementation')
        else:
            require(obs['status']=='counterexample' and 0<=obs['index']<n and
                    obs['expected']!=obs['actual'] and obs['check'] in
                    ('ready','valid','loss','head','serial'),'No functional witness')
        observed.append(obs)
    return observed


def prepare(c,label,root):
    src,tb,n,vectors=inputs(c,label)
    root.mkdir(exist_ok=False,parents=True)
    (root/'dut.sv').write_text(src)
    (root/'monitor.sv').write_text(tb)
    for i,vec in enumerate(vectors):
        (root/f'vectors-{i}').write_text(vec)
    return dict(task=c.key,case=label,source=fingerprint(src),bench=fingerprint(tb),
                observations=n,vectors=list(map(fingerprint,vectors)))


def one(c,label,root,reuse,command):
    info=prepare(c,label,root)
    builds,runs=command(root,info,reuse)
    result=dict(**info,builds=builds,runs=runs,reuse=reuse)
    validate(c,label,result)
    return result


def local(prefix):
    cc=['iverilog']
    run=['vvp']
    if prefix:
        lib=prefix.resolve()/'lib/ivl'
        cc=[prefix.resolve()/'bin/iverilog','-B',lib]
        run=[prefix.resolve()/'bin/vvp','-M',lib]
    def command(root,info,reuse):
        builds,runs=[],[]
        def invoke(args):
            pre=monotonic()
            r=subprocess.run(args,cwd=root,capture_output=True,timeout=10,check=True)
            return dict(exit=r.returncode,seconds=monotonic()-pre,stdout=sha256(r.stdout).hexdigest()),r.stdout
        binary=root/'unit'
        for i,h in enumerate(info['vectors']):
            if i==0 or not reuse:
                require(all(fingerprint((root/name).read_text())==info[k]
                            for name,k in [('dut.sv','source'),('monitor.sv','bench')]),'Source changed')
                build,_=invoke(cc+['-g2012','-s','monitor','-o','unit','monitor.sv','dut.sv'])
                builds.append(dict(build,binary=sha256(binary.read_bytes()).hexdigest()))
            (root/'input.mem').write_bytes((root/f'vectors-{i}').read_bytes())
            key=sha256(binary.read_bytes()).hexdigest()
            require(key==builds[-1]['binary'] and fingerprint((root/'input.mem').read_text())==h,'Drift')
            record,log=invoke(run+['unit'])
            runs.append(dict(record,binary=key,vectors=h,observation=interpret(log.decode(),info['observations'])))
        return builds,runs
    return command


def plan():
    for c in TASKS:
        for i,(label,_) in enumerate(controls(c)):
            for reuse in ((True,False) if i%2 else (False,True)) if label in COMPARE else (True,):
                yield c,label,reuse


def verify(data):
    require(len(data)==len(list(plan())), 'Incomplete campaign')
    stats={}
    prior={}
    for (c,label,reuse),row in zip(plan(),data):
        require(row['reuse'] is reuse,'Different treatment')
        obs=validate(c,label,row)
        require(prior.setdefault((c.key,label),obs)==obs,'Compilation changed behavior')
        if label not in COMPARE:
            continue
        key='once' if reuse else 'per_schedule'
        total=stats.setdefault(key,dict(compiles=0,compile_seconds=0,runs=0,simulation_seconds=0))
        total['compiles']+=len(row['builds'])
        total['runs']+=len(row['runs'])
        total['compile_seconds']+=sum(z['seconds'] for z in row['builds'])
        total['simulation_seconds']+=sum(z['seconds'] for z in row['runs'])
    return stats


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--prefix',type=Path)
    args=p.parse_args()
    out=args.out
    out.mkdir(exist_ok=False)
    command=local(args.prefix)
    records=[]
    with (out/'receipts.jsonl').open('x') as f:
        for i,(c,label,reuse) in enumerate(plan()):
            row=one(c,label,out/str(i),reuse,command)
            print(json.dumps(row,sort_keys=True),file=f,flush=True)
            records.append(row)
    print(json.dumps(verify(records),indent=2))
