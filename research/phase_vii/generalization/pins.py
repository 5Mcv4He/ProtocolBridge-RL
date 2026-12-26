"""Generate held-out byte diagnostics from actual simulations, with a Python oracle."""
from hashlib import sha256
import json
import os
from pathlib import Path
from random import Random
import re
import sys
from tempfile import TemporaryDirectory
from collections import Counter
from .cores import CORES,stimuli
from ..archive import load
from ..evidence import cases
from research.phase_vi.assets import require,pin
from research.phase_vi.screen import command
from research.phase_vi.pipeline import write

BENCH="""module tb;
reg clk,rst;
reg [15:0] d;
wire [15:0] y;
reg [16:0] seq[0:N-1];
integer k;
target dut(.clk(clk),.rst(rst),.d(d),.y(y));
initial begin
 $readmemh("vec.hex",seq);
 clk=0;
 for(k=0;k<N;k=k+1) begin
  {rst,d}=seq[k]; #3; clk=1; #4; $display("Y %b",y); clk=0; #2;
 end
 $finish;
end
endmodule
"""


def simulate(src,seq):
    iv=Path(os.environ['IV']).resolve()
    with TemporaryDirectory() as td:
        env=dict(PATH=os.defpath,TMPDIR=td)
        p=Path(td)
        (p/'vec.hex').write_text(''.join(f'{rst*65536+x:05x}\n' for rst,x in seq))
        (p/'tb.sv').write_text(BENCH.replace('N',str(len(seq))))
        (p/'core.sv').write_text(src)
        rc,log,tc=command([iv/'bin/iverilog','-B',iv/'lib/ivl','-g2012','-s','tb',
                           '-o','sim','tb.sv','core.sv'],env,td,15)
        require(rc==0,'Trusted core failed to compile: '+log[-140:])
        rc,log,ts=command([iv/'bin/vvp','-M',iv/'lib/ivl','sim'],env,td,15)
        vals=re.findall(r'^Y ([01]{16})$',log,re.M)
        require(not rc and len(vals)==len(seq),'Incomplete or unknown measurement')
        return [int(v,2) for v in vals],tc+ts


def generate():
    seen={tuple(sorted(r['pair'])) for k in ('wave','transfer') for r in load(k)}
    prior={p for r in load('wave') for p in r['parents']}
    rng=Random(117)
    panel=[]
    audit=[]
    for core in CORES:
        seq=list(stimuli(818))
        ref,elapsed=simulate(core.rtl(),seq)
        require(pin(core.rtl()) not in prior and ref==list(core.oracle(seq)),core.name)
        for i in range(2):
            src=core.rtl([i])
            bug,seconds=simulate(src,seq)
            require(pin(src) not in prior and ref!=bug,'Invalid control '+core.name)
            options=[]
            for shift in (0,8):
                same={}
                for j,(x,y) in enumerate(zip(ref,bug,strict=True)):
                    a,b=(x>>shift)&255,(y>>shift)&255
                    if a==b and j%33:
                        same.setdefault(j%33,[]).append(j)
                for j,(x,y) in enumerate(zip(ref,bug,strict=True)):
                    a,b=(x>>shift)&255,(y>>shift)&255
                    if a!=b and j%33 in same:
                        k=rng.choice(same[j%33])
                        options.append((j,k,shift,a,b,ref[k]>>shift&255))
            rng.shuffle(options)
            selected=0
            for j,k,shift,a,b,c in options:
                signature=tuple(sorted((a,b)))
                if signature in seen:
                    continue
                seen.add(signature)
                # Test IDs are opaque references to specific reset-to-observation prefixes.
                panel.append(dict(task=f'{core.name}-{i}-{j}-{shift}',family=core.name,
                    defect=i,parents=[pin(core.rtl()),pin(src)],edge=j,control=k,shift=shift,
                    pair=[a,b],same=c,hit=list(map(int,f'{j:04}')),miss=list(map(int,f'{k:04}'))))
                selected+=1
                if selected==4:
                    break
            audit.append(dict(source=core.name,defect=i,selected=selected,cycles=len(seq),
                errors=sum(x!=y for x,y in zip(ref,bug)),sha=pin(src),ref=pin(core.rtl()),
                trace=pin(str(bug)),oracle=pin(str(ref)),seconds=seconds+(elapsed if i==0 else 0)))
    return panel,audit


def contexts(panel):
    tests={}
    for mode in ['direct','reverse','select','chain','field','hex']:
        rows=[]
        for item in panel:
            for q in cases(item,'reverse' if mode in ('field','hex') else mode):
                if mode=='field':
                    q['text']=q['text'].replace('Predicted RTL output byte:','Expected pin sample:').replace(
                        'B=', 'revision B: ').replace('A=', 'revision A: ').replace('Measured:', 'Scope reads')
                elif mode=='hex':
                    q['text']=re.sub(r'(?<!\d)\d{3}(?!\d)',lambda m:f'0x{int(m[0]):02X}',q['text'])
                q['mode']=mode
                rows.append(q)
        tests[mode]=rows
    return tests


if __name__=='__main__':
    panel,audit=generate()
    print([(r['source'],r['defect'],r['errors'],r['selected']) for r in audit])
    write(Path(sys.argv[1]),dict(panel=panel,audit=audit,test=contexts(panel)))
