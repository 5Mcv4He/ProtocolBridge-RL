"""Controlled scan tests. Change one engineering factor within each stratum."""
from collections import Counter, defaultdict
from itertools import product
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from task_families.scan_shadow.design import targets, LEGAL, FAULTS
from task_families.scan_shadow.verify import policy
from research.phase_vi.pipeline import read, write, database
from research.phase_vi.assets import require, pin
from research.phase_vi.screen import command, strip_comments
from research.phase_vi.factory import identity

AXES = ('collision','bank','serial_shift','compact','redirect','mask_change','capture_write')
GRID = list(product((0,1),repeat=len(AXES)))


def scenario(contract, factors):
    conflict, owner, shift, multiplex, redirect, delta, early = factors
    live = [0,0]
    # Synchronous reset with a simultaneous discarded write.
    yield (1,0,0,3,1,0,65535,1,1,3735), (0,0,0,0)
    for bank,n in enumerate([0x93e5,0xc578]):
        live[bank] = n
        yield (0,0,0,0,0,0,0,1,bank,n), (0,0,*live)
    shadow = live[owner]
    cap = 0x8d5b
    mask = cap if not delta else cap^65535
    for step in (1, 2 if shift else 0, 3):
        for phase in range(3 if multiplex else 1):
            last = not multiplex or phase==2
            enable = last and (step==3 or (step==1 and early))
            sel = owner if step==1 or conflict else 1-owner
            host = 0x5a8c if step==1 else 0x6916
            choose = owner if step==1 else owner^redirect
            row = (0,multiplex,phase,step if last else 3,
                   int(phase!=1)^multiplex,choose,cap if step==1 else mask,int(enable),sel,host)
            serial = valid = 0
            if last and step==2:
                serial = shadow%2
                valid = 1
                shadow = 32768+shadow//2
            if last and step==3:
                m = cap if contract.snapshot else mask
                prev = live[owner]
                live[owner] = prev & ~(shadow & m) if contract.clear else (prev & ~m)|(shadow & m)
            if enable and (step!=3 or not conflict or contract.host_wins):
                live[sel] = host
            yield row,(valid,serial,*live)


def vectors(c, generator=scenario, grid=GRID):
    tb = ['module audit; reg clk, rst, compact, pin, choose, host_we, host_sel;',
          'reg [1:0] phase,op; reg [15:0] mask,host_data;',
          'wire valid,serial; wire [15:0] a,b; target dut(.*);',
          'integer j; reg [41:0] mem [0:2047]; initial begin $readmemh("run.mem",mem); clk=0;',
          'for(j=0;j<N;j=j+1) begin',
          '{rst,compact,phase,op,pin,choose,mask,host_we,host_sel,host_data}=mem[j];',
          '#3 clk=1; #3 clk=0; #1 $display("Q %b",{valid,serial,a,b});',
          'end $finish; end endmodule']
    mem, expected, labels = [], [], []
    for i, x in enumerate(grid):
        for step,(row,y) in enumerate(generator(c,x)):
            bits = ''.join(format(v,f'0{w}b') for v,w in zip(row,(1,1,2,2,1,1,16,1,1,16),strict=True))
            require(len(bits)==42,'Input width')
            mem.append(f'{int(bits,2):x}')
            expected.append((y[0]<<33)|(y[1]<<32)|(y[2]<<16)|y[3])
            labels.append((i,step))
    return '\n'.join(tb).replace('j<N','j<'+str(len(mem))), '\n'.join(mem)+'\n', expected, labels


def grade(material,src):
    tb,mem,expected,labels = material
    iv = Path(os.environ['IV']).resolve()
    with TemporaryDirectory() as td:
        env = dict(PATH=os.defpath,TMPDIR=td)
        for file,text in [('tb.sv',tb),('run.mem',mem),('rtl.sv',strip_comments(src))]:
            (Path(td)/file).write_text(text)
        rc,_,tc = command([iv/'bin/iverilog','-B',iv/'lib/ivl','-g2012','-s','audit',
                             '-o','sim','tb.sv','rtl.sv'],env,td,30)
        if rc:
            return dict(status='compile' if rc>0 else 'unknown', seconds=tc, sha=pin(src))
        rc,log,ts = command([iv/'bin/vvp','-M',iv/'lib/ivl','sim'],env,td,30)
    values = re.findall('^Q ([01zx]{34})$',log,re.M)
    require(rc==0 and len(values)==len(expected),'Incomplete scan')
    failed = {}
    for (item,step),y,actual in zip(labels,expected,values,strict=True):
        if actual!=format(y,'034b'):
            failed.setdefault(item,[step,y,actual])
    return dict(status="resolved",failed=sorted(failed), earliest=next(iter(failed.values()),None),
                seconds=tc+ts, output=identity(values), sha=pin(src))


def effects(failed):
    fail = set(failed)
    result = {}
    for j,k in enumerate(AXES):
        stride = 1 << (len(AXES)-1-j)
        flips = [i for i in range(len(GRID)) if not i&stride and i not in fail and i+stride in fail]
        result[k] = flips
    return result


def run(index,out, make=vectors):
    with database(index) as db:
        for c in targets():
            material = make(c)
            for name in LEGAL+FAULTS:
                result = grade(material,c.program(name))
                write(out/'controls'/c.name/name,result)
                require(bool(result['failed'])==(name in FAULTS),c.name+' '+name)
            print('controls',c.name,flush=True)
        for c in targets():
            material = make(c)
            sql = """select id,reward,sha,content from session join revision using(id)
                     join blob using(sha) where task=? and family='scan_shadow' and kind='submission'"""
            for k,reward,h,src in db.execute(sql,(c.name,)):
                if reward is None:
                    continue
                require(h==pin(src), "Submission drift")
                p = out/'measured'/c.name/h
                if not p.exists():
                    write(p,dict(status="profile",sha=h) if policy(src) else grade(material,src))
            print('measured',c.name,flush=True)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
