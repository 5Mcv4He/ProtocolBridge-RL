"""Port-level FIFO stimulus repair from real paired submissions, scoped to cell substitutions."""
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_checkpoint import HOME,dump,read,sha,require
from task_families.diagnostics_v1 import bench,oracle,objects

ROOT = HOME/'paired-study'
OUTPUT = ROOT/'fifo-edit.json'
DETECT = '2a6934c9ce425c7ff8e0-01'
ISOLATE = '2ea7def1fe478afce8e4-01'
TASKS = [('deepseek',DETECT),('deepseek',ISOLATE),('qwen',ISOLATE)]
C = dict(depth=5,task_id='fifo_checker_d5_v1')
BANK = ('direct',)+objects.controls(C)


def seed(provider,key):
    require(provider in ('qwen','deepseek') and key in (DETECT,ISOLATE),'Unknown origin')
    path = ROOT/'training'/f'{provider}-{key}.json'
    d = read(path)
    raw = d['submission'].encode()
    rows = objects.parse(C,raw)
    goal = 'detect' if key==DETECT else 'isolate'
    t = d['terminal']
    require(d['task']['task_id']==f'diag_{goal}_fifo_checker_d5_v1' and d['trial']==path.stem
            and sha256(raw).hexdigest()==t['source_sha256'] and t['verification_complete']
            and t['compile_exit']==t['simulation_exit']==0 and t['checked']==len(rows)*6
            and t['evaluation_role']=='terminal' and t['reward']==int(sufficient(rows,goal)),
            'Original verdict or source differs')
    return d,rows,goal


def collisions(rows):
    traces = {k:objects.predict(C,rows,k) for k in BANK}
    return [[a,b] for a,b in combinations(BANK,2) if traces[a]==traces[b]]


def sufficient(rows,goal):
    require(goal in ('detect','isolate'),'Unknown goal')
    return not any(goal=='isolate' or a=='direct' for a,b in collisions(rows))


def changes(before,after):
    require(len(before)==len(after),'No insertion or deletion')
    return sum(x!=y for a,b in zip(before,after) for x,y in zip(a,b))


def edits(rows,n):
    # All ID operations in these five machines are equality tests. A bijection
    # fixing existing IDs maps n edited cells into old IDs plus at most n fresh
    # names. The held-out device is deliberately outside this reduction.
    used = {x for _,a,b in rows for x in (a,b)}
    ids = sorted(used)+sorted(set(range(256))-used)[:n]
    for positions in combinations(range(len(rows)*3),n):
        fields = [divmod(p,3) for p in positions]
        opts = [[x for x in (range(5) if j==0 else ids) if x!=rows[i][j]] for i,j in fields]
        for values in product(*opts):
            candidate = [a[:] for a in rows]
            for (i,j),x in zip(fields,values):
                candidate[i][j] = x
            yield candidate


def repair(rows,goal):
    require(not sufficient(rows,goal),'Already sufficient')
    rejected = {}
    for n in range(1,4):
        for i,seq in enumerate(edits(rows,n),1):
            if sufficient(seq,goal):
                return seq,rejected
        rejected[str(n)] = i
    raise ValueError('No repair within the declared budget')


def material(provider,key,folder=None):
    d,rows,goal = seed(provider,key)
    fixed,counts = repair(rows,goal)
    n = changes(rows,fixed)
    spec = d['initial']['spec.md']+f"""
## Repair the supplied trace

Keep the same row count and change at most {n} integer fields across the
entire array. Each changed op, incoming ID or retired ID counts separately.
The task still requires the original {goal} objective. Whitespace is free.
"""
    if folder is not None:
        folder.mkdir(parents=True,exist_ok=False)
        (folder/'spec.md').write_text(spec)
        (folder/'tests.json').write_bytes(d['submission'].encode())
    return dict(parent=d['trial'],goal=goal,source=d['terminal']['source_sha256'],
                spec=sha256(spec.encode()).hexdigest(),length=len(rows),budget=n,
                smaller_rejected=counts,collisions=collisions(rows)),fixed


def check_scope(info,raw):
    provider,key = info['parent'].split('-',1)
    d,rows,goal = seed(provider,key)
    require(d['terminal']['source_sha256']==info['source'] and goal==info['goal'],'Wrong parent')
    proposal = objects.parse(C,raw)
    require(changes(rows,proposal)<=info['budget'],'Too many edits')
    return proposal


def boundary(depth):
    # Detect needs a valid full exchange, an incorrect ID on a nonempty
    # pop, then idle in error. With d+3 slots, the d pushes use all slack.
    # The compare-new-ID mutant can first differ only on one of two pops.
    # Enumerate equality outcomes, independent of the actual ID names.
    obj = dict(depth=depth,task_id=f'fifo_checker_d{depth}_v1')
    prefix = [[1,i,0] for i in range(depth)]
    results = []
    for match_exchange,match_bad_pop in product((False,True),repeat=2):
        rows = prefix+[[3,0 if match_exchange else 2,0],[2,9 if match_bad_pop else 0,9],[0,0,0]]
        traces = [objects.predict(obj,rows,k) for k in BANK]
        results.append(len(set(traces)))
    require(max(results)==4,'Shorter isolation found')
    good = prefix+[[3,0,0],[2,0,1],[2,0,9],[0,0,0]]
    require(len({objects.predict(obj,good,k) for k in BANK})==5,'Missing sharp upper bound')
    return dict(depth=depth,tight_length_signatures=results,minimum_isolation=len(good)),good


def run_pins(obj,goal,rows,compiler,runtime):
    with TemporaryDirectory() as tmp:
        raw = json.dumps(rows).encode()
        require(objects.parse(obj,raw)==rows,'Out of input language')
        tb = bench.render(obj,rows,'terminal')
        (Path(tmp)/'tb.sv').write_bytes(tb)
        subprocess.run([*compiler,'-g2012','-s','tb','-o','sim','tb.sv'],cwd=tmp,
                       capture_output=True,timeout=20,check=True)
        log = subprocess.run([*runtime,'sim'],cwd=tmp,capture_output=True,timeout=15,check=True).stdout
        grade = oracle.audit(obj,goal,rows,log.decode())
        return dict(**grade,stimulus=sha256(raw).hexdigest(),bench=sha256(tb).hexdigest(),
                    samples=sha256(b'\n'.join(line for line in log.splitlines() if line.startswith(b'PB_'))).hexdigest())


def build(compiler,runtime):
    records = {}
    for provider,key in TASKS:
        info,fixed = material(provider,key)
        d,rows,goal = seed(provider,key)
        diff = [(i,j) for i in range(len(rows)) for j in range(3) if rows[i][j]!=fixed[i][j]]
        cases = []
        for mask in range(1<<len(diff)):
            seq = [a[:] for a in rows]
            for bit,(i,j) in enumerate(diff):
                if mask>>bit&1:
                    seq[i][j]=fixed[i][j]
            check_scope(info,json.dumps(seq).encode())
            result = run_pins(C,goal,seq,compiler,runtime)
            require(result['reward']==int(mask+1==1<<len(diff)),'Unexpected subset outcome')
            cases.append(result)
        records[d['trial']] = dict(**info,subset_runs=cases,edits=[[i,j,fixed[i][j]] for i,j in diff])
    comparison = {}
    for depth in (2,3,5):
        proof,good = boundary(depth)
        obj = dict(depth=depth,task_id=f'fifo_checker_d{depth}_v1')
        near = good[:-3]+good[-2:]
        tests = [run_pins(obj,'isolate',v,compiler,runtime) for v in (near,good)]
        require([t['reward'] for t in tests]==[0,1],'Boundary not reproduced')
        comparison[str(depth)] = dict(**proof,runs=tests)
    _,short,_ = seed('qwen',DETECT)
    short_run = run_pins(C,'isolate',short,compiler,runtime)
    require(short_run['detected']==4 and short_run['distinct_signatures']==4
            and short_run['reward']==0,'Different objective')
    return dict(schema='paired-fifo-cell-repair-v1',records=records,bounds=comparison,
                successful_detection_as_isolation=short_run,model_starts=0,industrial_admission=False,
                sources={Path(f).name:sha(f) for f in (__file__,objects.__file__,oracle.__file__,bench.__file__)})


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--starter',choices=[p+'-'+k for p,k in TASKS])
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    if args.starter:
        require(args.out is not None,'Supply a fresh starter directory')
        material(*args.starter.split('-',1),args.out)
    else:
        require(build(['iverilog'],['vvp'])==read(OUTPUT),'Different local evidence')
        print('FIFO controls and scope verified')
