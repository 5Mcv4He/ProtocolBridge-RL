"""Turn one-factor failures into new discrimination exercises. Evaluation material, never fit."""
import json
import sys
from pathlib import Path
from collections import Counter

from .legal import AXES, GRID, effects, vectors
from .evidence import cases
from research.phase_vi.assets import pin, require
from research.phase_vi.pipeline import read,write,database
from research.phase_vi.screen import command, strip_comments
from task_families.scan_shadow.design import targets
import os
import re
from tempfile import TemporaryDirectory


def replay_edge(src, c, i):
    """Fresh DUT. Drive each named signal, observe fields separately on the falling edge."""
    from .legal import scenario
    flow = list(scenario(c,GRID[i]))
    drivers = ['rst','compact','phase','op','pin','choose','mask','host_we','host_sel','host_data']
    body = ['module check7; reg clk, rst, compact,pin,choose,host_we,host_sel; reg [1:0] phase,op;',
        'reg [15:0] mask,host_data; wire valid,serial; wire [15:0] a,b; target unit(.*);',
        'initial begin clk=0;']
    for step,(row,_) in enumerate(flow):
        body += [f'{key}={number};' for key,number in zip(drivers,row,strict=True)]
        body += ['#4 clk=1; #4 clk=0; $display("Y %d %d %d %d",valid,serial,a,b);']
    body.append('$finish; end endmodule')
    iv = Path(os.environ['IV']).resolve()
    with TemporaryDirectory() as td:
        env = dict(PATH=os.defpath,TMPDIR=td)
        (Path(td)/'u.sv').write_text(strip_comments(src))
        (Path(td)/'t.sv').write_text('\n'.join(body))
        rc,_,_ = command([iv/'bin/iverilog','-B',iv/'lib/ivl','-g2012','-s','check7',
                           '-o','sim','t.sv','u.sv'],env,td,30)
        require(rc==0,'Could not compile witness')
        rc,log,_ = command([iv/'bin/vvp','-M',iv/'lib/ivl','sim'],env,td,30)
    vals = [tuple(map(int,x.split()[1:])) for x in log.splitlines() if x.startswith('Y ')]
    require(rc==0 and len(vals)==len(flow),'Incomplete witness')
    return [(expected,got) for (_,expected),got in zip(flow,vals,strict=True)]


def generate(rows, panel, db):
    tasks = {c.name:c for c in targets()}
    seen = {tuple(sorted(x['pair'])) for x in panel}
    parents = {h for x in panel for h in x['parents']}
    selected = Counter()
    for row in sorted(rows,key=lambda x:x['sha']):
        if not row['failed'] or row['sha'] in parents or row['reward']!=0:
            continue
        h = row['sha']
        c = tasks[row['task']]
        pairs = effects(row['failed'])
        valid = [k for k in AXES if pairs[k]]
        if not valid:
            continue
        axis = min(valid,key=lambda x:selected[x])
        miss = pairs[axis][0]
        hit = miss+(1<<(len(AXES)-1-AXES.index(axis)))
        src, = db.execute('select content from blob where sha=?',(h,)).fetchone()
        require(pin(src)==h,'Bad source')
        ok,bad = [replay_edge(src,c,i) for i in (miss,hit)]
        require(all(y==v for y,v in ok) and any(y!=v for y,v in bad),'Grid disagreement')
        step,(a,b) = next((i,v) for i,v in enumerate(bad) if v[0]!=v[1])
        field = next(i for i in range(4) if a[i]!=b[i])
        shift = 0 if (a[field]^b[field])&255 else 8
        x,y,z = [(v[field]>>shift)&255 for v in (a,b,ok[min(step,len(ok)-1)][0])]
        if tuple(sorted((x,y))) in seen:
            continue
        parents.add(h)
        seen.add(tuple(sorted((x,y))))
        selected[axis] += 1
        yield dict(task=h,trial=row['key'],contract=c.name,axis=axis,step=step,field=field,shift=shift,
                   clean_step=min(step,len(ok)-1),miss=list(GRID[miss]),hit=list(GRID[hit]),pair=[x,y],same=z)


if __name__=='__main__':
    with database(Path(sys.argv[1])) as db:
        rows = list(generate(read(Path(sys.argv[2])), read(Path(sys.argv[3])),db))
    print(len(rows),Counter(r['axis'] for r in rows))
    write(Path(sys.argv[4]),rows)
