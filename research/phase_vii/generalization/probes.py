"""Find diagnostic trees from Icarus traces. Every probe is a reset-to-cycle read."""
import itertools
from collections import defaultdict,Counter
import os,sys
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from .cores import CORES,stimuli
from .pins import simulate
from .systems import targets,TARGETS,statement,invert
from research.phase_vi.screen import command
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import write


def bench(c,lines):
    iw,ow=[sum(w for w,k in side) for side in (c.inputs,c.outputs)]
    require(all(len(r)==iw+ow for r in lines),'pin shape')
    def bus(items,word):
        start=sum(w for w,k in items)
        for w,name in items:
            start-=w
            yield f'.{name}({word}[{start+w-1}:{start}])'
    ports=','.join([*bus(c.inputs,'u'),*bus(c.outputs,'v')])
    n=len(lines)
    text=f"""module test;
reg clk;
reg [{iw-1}:0] u;
wire [{ow-1}:0] v;
reg [{iw-1}:0] stream[0:{n-1}];
integer i;
target dut(.clk(clk),{ports});
initial begin
 clk=0; $readmemb("inputs",stream);
 for(i=0;i<{n};i=i+1) begin
  u=stream[i]; #3; $display("READ %b",v); #2; clk=1; #3; clk=0;
 end
 $finish;
end
endmodule
"""
    return text,'\n'.join(r[:iw] for r in lines)+'\n'


def observe(c,src,lines,unit='target'):
    text,memory=bench(c,lines)
    require(unit.isascii() and unit.isidentifier(),'Unsupported module')
    text=text.replace('target dut(',unit+' dut(')
    n=len(lines)
    iv=Path(os.environ['IV']).resolve()
    with TemporaryDirectory() as td:
        p=Path(td)
        (p/'top.sv').write_text(text)
        (p/'dut.sv').write_text(src)
        (p/'inputs').write_text(memory)
        env=dict(PATH=os.defpath,TMPDIR=td)
        rc,_,tc=command([iv/'bin/iverilog','-B',iv/'lib/ivl','-g2012','-s','test','-o',
                         'sim','top.sv','dut.sv'],env,td,15)
        require(not rc,'Compilation error')
        rc,log,ts=command([iv/'bin/vvp','-M',iv/'lib/ivl','sim'],env,td,15)
    values=[x[5:] for x in log.splitlines() if x.startswith('READ ')]
    require(not rc and len(values)==n,'Missing cycles')
    return values,tc+ts


def sources():
    for core in CORES:
        seq=list(stimuli(51871,80))
        docs=[]
        for m in ((),(0,),(1,),(0,1)):
            src=core.rtl(m)
            values,cost=simulate(src,seq)
            if not m:
                require(values==list(core.oracle(seq)),'Wrong reference')
            docs.append((pin(src),[f'{v:016b}' for v in values],cost))
        yield 'new',core.name,pin(str(seq)),docs
    for group,c,g,legal in targets():
        ref=c.source(legal[0])
        lines=g.steps.material(c,'public')[1].splitlines()
        docs=[]
        for i,j in itertools.product((0,1,2),repeat=2):
            src=ref
            for site,key in zip(TARGETS[c.family],(i,j)):
                if key:
                    old=statement(src,site[0])
                    src=src.replace(old,invert(old,site[key]))
            values,cost=observe(c,src,lines)
            if not i and not j:
                require(all(x.endswith(y) for x,y in zip(lines,values,strict=True)),'Pin order '+c.family)
            docs.append((pin(src),values,cost))
        yield group,c.family,pin(str(lines)),docs


def trees(docs):
    width=len(docs[0][1][0])
    # Only consider fully determined columns, including the faulty implementations.
    for ids in itertools.combinations(range(len(docs)),4):
        if ids[0]!=0:
            break
        views=defaultdict(list)
        for t,outputs in enumerate(zip(*(docs[i][1] for i in ids),strict=True)):
            for bit,values in enumerate(zip(*outputs,strict=True)):
                if set(values)=={'0','1'}:
                    views[tuple(int(v) for v in values)].append((t,width-bit-1))
        for start in sorted(v for v in views if sum(v)==2):
            # Secondary tests each distinguish just one branch. No fixed second
            # test can identify all four possibilities.
            branches=[]
            for value in [0,1]:
                branches.append([v for v in views if
                    len({b for a,b in zip(start,v) if a==value})==2 and
                    len({b for a,b in zip(start,v) if a!=value})==1])
            if all(branches):
                yield ids,views,start,branches


def build():
    rng=Random(9362)
    panel=[]
    for group,name,stimulus,docs in sources():
        choices=list(trees(docs))
        record=dict(group=group,object=name,stimulus=stimulus,seconds=sum(t for h,v,t in docs),
            variants=[dict(sha=h,pins=pin(str(v))) for h,v,t in docs],choices=len(choices),trials=[])
        if choices:
            # Counterbalance address labels and the wiring of the two tests.
            for replica in range(4):
                ids,views,start,branches=rng.choice(choices)
                cols=[start]+[rng.choice(x) for x in branches]
                if replica%2:
                    cols[1],cols[2]=cols[2],cols[1]
                picks=[rng.choice(views[x]) for x in cols]
                order=list(range(4))
                rng.shuffle(order)
                record['trials'].append(dict(ids=[ids[i] for i in order],probes=picks,
                    matrix=[[v[i] for v in cols] for i in order]))
        panel.append(record)
        print(name,len(choices),flush=True)
    return panel


if __name__=='__main__':
    write(Path(sys.argv[1]),build())
