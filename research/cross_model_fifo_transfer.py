"""Bounded cell repair on the four failed depth-two submissions. Local controls only."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from research import cross_model_fifo_edit as lab
from research.cross_model_checkpoint import dump,read,require,sha

ROOT = lab.ROOT
FILE = ROOT/'fifo-depth-two.json'
OBJ = dict(depth=2,task_id='fifo_checker_d2_v1')
IDS = [f'{provider}-84ad04ee93f0efaec10e-0{n}'
       for provider in ('deepseek','qwen') for n in (1,2,3)]


def signatures(rows):
    return len({lab.objects.predict(OBJ,rows,key) for key in lab.BANK})


def load(trial):
    require(trial in IDS, 'Unknown parent')
    row = read(ROOT/'training'/(trial+'.json'))
    terminal = row['terminal']
    raw = row['submission'].encode()
    rows = lab.objects.parse(OBJ,raw)
    require(row['trial']==trial and row['task']['task_id']=='diag_isolate_fifo_checker_d2_v1'
            and terminal['source_sha256']==sha256(raw).hexdigest()
            and terminal['verification_complete'] and terminal['evaluation_role']=='terminal'
            and terminal['compile_exit']==terminal['simulation_exit']==0
            and terminal['checked']==len(rows)*6 and terminal['reward']==int(signatures(rows)==5),
            'Wrong task, source, or outcome')
    return row,rows


def solve(rows):
    # Equality-only ID comparisons allow one fresh symbol per changed field.
    rejected = []
    for count in (1,2,3):
        for index,probe in enumerate(lab.edits(rows,count),1):
            if signatures(probe)==5:
                return probe,rejected
        rejected.append(index)
    # Check a constructive upper bound only after excluding cheaper repairs.
    witness = [[1,10,0],[1,20,0],[3,10,10],[2,0,20],[2,0,0],[0,0,0],[2,0,0]]
    require(lab.changes(rows,witness)==4 and signatures(witness)==5,'No four-field witness')
    return witness,rejected


def material(trial):
    row,rows = load(trial)
    require(row['terminal']['reward']==0,'Successful parent')
    fixed,rejected = solve(rows)
    budget = lab.changes(rows,fixed)
    require(budget==1+len(rejected),'Unproven budget')
    spec = row['initial']['spec.md']+f"""
## Repair the supplied test

Keep the row count and order. Change at most {budget} integer fields.
Changing the op, incoming ID or retired ID costs one field each. Whitespace
is free. The original pairwise isolation objective still applies.
"""
    return spec,row['submission'],rows,fixed,rejected


def check(rows,raw,budget,compiler,runtime):
    proposal = lab.objects.parse(OBJ,raw)
    require(lab.changes(rows,proposal)<=budget,'Edit budget exceeded')
    return lab.run_pins(OBJ,'isolate',proposal,compiler,runtime)


def replay(compiler,runtime):
    require(lab.BANK==('direct',)+lab.objects.controls(OBJ),'Changed comparison set')
    results = {}
    for trial in IDS:
        row,rows = load(trial)
        record = dict(parent=sha(ROOT/'training'/(trial+'.json')),source=row['terminal']['source_sha256'],
                      length=len(rows),signatures=signatures(rows))
        results[trial] = record
        if row['terminal']['reward']:
            control = check(rows,row['submission'].encode(),0,compiler,runtime)
            require(control['reward']==1,'Successful submission did not reproduce')
            record['positive'] = control
            continue
        spec,_,_,fixed,rejected = material(trial)
        diff = [[i,j,b] for i,pair in enumerate(zip(rows,fixed))
                for j,(a,b) in enumerate(zip(*pair)) if a!=b]
        runs = []
        for mask in range(1<<len(diff)):
            probe = [r[:] for r in rows]
            for bit,(i,j,value) in enumerate(diff):
                if mask>>bit&1:
                    probe[i][j] = value
            result = check(rows,json.dumps(probe).encode(),len(diff),compiler,runtime)
            require(result['reward']==int(mask+1==1<<len(diff))==int(signatures(probe)==5),
                    'Unexpected subset outcome')
            runs.append(result)
        record.update(spec=sha256(spec.encode()).hexdigest(),edits=diff,smaller_rejected=rejected,
                      subset_runs=runs)
    return dict(records=results,model_starts=0,industrial_admission=False,
                code={Path(m.__file__).name:sha(m.__file__) for m in (lab,lab.objects,lab.oracle,lab.bench)},
                generator=sha(__file__))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--parent',choices=IDS)
    cli.add_argument('--out',type=Path)
    cli.add_argument('--candidate',type=Path)
    args = cli.parse_args()
    if args.parent:
        require(bool(args.out)!=bool(args.candidate),'Choose one output or candidate')
        spec,starter,rows,fixed,_ = material(args.parent)
        if args.out:
            args.out.mkdir(exist_ok=False)
            (args.out/'spec.md').write_text(spec)
            (args.out/'tests.json').write_text(starter)
        else:
            grade = check(rows,args.candidate.read_bytes(),lab.changes(rows,fixed),['iverilog'],['vvp'])
            print(grade['reward'])
    else:
        require(not args.out and not args.candidate,'Parent required')
        require(read(FILE)==replay(['iverilog'],['vvp']),'Depth-two replay changed')
        print('Six parent submissions reproduced. Four local repairs verified.')
