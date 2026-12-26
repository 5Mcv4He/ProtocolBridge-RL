"""A factorial pin challenge, with whole-trajectory sampling and two independent peers."""
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import re
import sys

from research.phase_vi.assets import pin, require
from research.phase_vi.clocked import alphabet, ports
from research.phase_vi.factory import identity
from research.phase_vi.screen import command, strip_comments
from research.phase_vi.pipeline import database, read, write


def schedules(sig):
    # Same number of tests and clocks for each input distribution. Prefixes are nested.
    levels = alphabet(sig)
    width = sum(w for _,w in sig[0])
    mask = (1<<width)-1
    for i, triple in enumerate(product(levels, repeat=3)):
        raw = [int(pin(f'pb7-a-{i}-{pb7_tick}'),16) for pb7_tick in range(12)]
        yield 'legacy', list(triple)+[levels[x%4] for x in raw[3:]]
        yield 'wide', [x & mask for x in raw]
        yield 'biased', [x & mask if t%4==0 else mask if t%4==1 else
                         mask^(1<<(x%width)) if t%4==2 else 0 for t,x in enumerate(raw)]


def bench(sig):
    ins, outs = sig
    size = sum(w for _,w in ins)
    width = sum(w for _,w in outs)
    declarations = '\n'.join(f'{kind} [{w-1}:0] {name};'
        for side, kind in [(ins, 'reg'),(outs, 'wire')] for name,w in side)
    drive, sample = (','.join(k for k,_ in side) for side in sig)
    vectors = [str(v) for _, word in schedules(sig) for v in word]
    lines = '\n'.join(f"{int(v):x}" for v in vectors)+'\n'
    return f"""module probe;
reg clk,rst;
{declarations}
reg [{size-1}:0] stim [0:{len(vectors)-1}];
integer seq,pb7_tick;
target dut(.*);
initial begin
 $readmemh("vectors.mem",stim);
 clk=0;
 for(seq=0;seq<{len(vectors)//12};seq=seq+1) begin
  rst=1; {{{drive}}}=0; repeat (2) begin #2 clk=1; #2 clk=0; end
  rst=0;
  for(pb7_tick=0;pb7_tick<12;pb7_tick=pb7_tick+1) begin
   {{{drive}}}=stim[seq*12+pb7_tick]; #2 clk=1; #2 clk=0; #1 $display("R %b",{{{sample}}});
  end
 end
 $finish;
end
endmodule
""", lines, width


def measure(src):
    sig = ports(src)
    tb, mem, width = bench(sig)
    iv = Path(os.environ['IV']).resolve()
    with TemporaryDirectory() as td:
        env = dict(PATH=os.defpath,TMPDIR=td)
        for file, text in [('tb.sv',tb), ('vectors.mem',mem), ('target.sv',strip_comments(src))]:
            (Path(td)/file).write_text(text)
        rc, _, tc = command([iv/'bin/iverilog','-B',iv/'lib/ivl','-g2012','-s','probe',
                             '-o','sim','tb.sv','target.sv'],env,td,30)
        require(rc==0, 'Recompile failed')
        rc, log, ts = command([iv/'bin/vvp','-M',iv/'lib/ivl','sim'],env,td,30)
    values = re.findall('^R ([10zx]+)$',log,re.M)
    require(rc==0 and len(values)==2304 and all(len(v)==width for v in values), 'Bad pin transcript')
    return dict(sha=pin(src), times=[tc,ts], stimulus=pin(mem), driver=pin(tb),
        samples=[int(v,2) if not set(v)-set('01') else None for v in values])


def groups(proxy):
    refs = read(proxy/'references.json')
    for r in read(proxy/'finals.json'):
        if not r['errors']:
            yield r,refs[r['group']][:2]


def run(index, proxy, out):
    items = list(groups(proxy))
    ids = sorted({h for f,refs in items for h in [f['sha'], *refs]})
    with database(index) as db:
        for i,h in enumerate(ids):
            dest = out/h
            if not dest.exists():
                src, = db.execute('select content from blob where sha=?',(h,)).fetchone()
                require(pin(src)==h,'Corrupt source')
                write(dest,measure(src))
            if i%250==0:
                print(i,len(ids),flush=True)
    collect(proxy,out)


def collect(proxy,out):
    stats = Counter()
    rows = []
    for f,refs in groups(proxy):
        keys = [f['sha'],*refs]
        docs = [read(out/h) for h in keys]
        require([r['sha'] for r in docs]==keys and
                len({(r['driver'],r['stimulus']) for r in docs})==1,'Inconsistent comparison')
        hits = {}
        stats['cases'] += 1
        ok = True
        for i,(v,a,b) in enumerate(zip(*(r['samples'] for r in docs),strict=True)):
            if None in (v,a,b) or a!=b:
                ok = False
                continue
            if v==a:
                continue
            t = i%12+1
            mode = ('legacy','wide','biased')[(i//12)%3]
            require(mode!='legacy' or t>3, 'Clock grid drift')
            if mode not in hits or t<hits[mode]['cycle']:
                hits[mode] = dict(cycle=t, test=i//12, got=v, peer=a)
        rows.append(dict(**f, refs=refs, hits=hits, clean=ok))
        if not ok:
            stats['inconclusive'] += 1
            continue
        stats['any'] += bool(hits)
        for mode in ('legacy','wide','biased'):
            for depth in (3,6,12):
                stats[mode+str(depth)] += mode in hits and hits[mode]['cycle']<=depth
    write(out/'findings.json',rows)
    write(out/'counts.json',stats)
    print(stats)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
