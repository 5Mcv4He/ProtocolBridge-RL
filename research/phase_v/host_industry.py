"""Grade whole property banks on sampled trigger and failure pulses in a real SVA engine."""
from collections import defaultdict
from itertools import product

from research.phase_ii.audit import fingerprint,require
from . import host_wave as wave, production_results as study

engine = wave.engine


def assemble(p,candidates):
    # No user text enters the simulator. Render only parsed, allowlisted atoms.
    names = ','.join(p.pins.split())
    rules = []
    for i,(rule,_,_) in enumerate(candidates):
        trigger = rule.render().split(' |')[0]
        rules.append(f"""
    h{i}: cover property (@(posedge clk) disable iff (rst) {trigger}) hit[{i}]=1;
    f{i}: assert property (@(posedge clk) disable iff (rst) {rule.render()}) else failed[{i}]=1;""")
    # Each pair starts after cancellation. Sample the second trigger too.
    vectors = []
    for x,y in product(p.vectors(),repeat=2):
        for reset,v,prev in ((1,y,None),(0,x,None),(0,y,x)):
            hit = not reset and p.trigger(*v)
            due = (prev is not None and p.trigger(*prev)) if p.later else hit
            vectors.append(''.join(map(str,map(int,(reset,*v,hit,due and not p.consequence(*v))))))
    n = len(candidates)
    mask = ''.join(str(1-ok) for _,ok,_ in reversed(candidates))
    src = f"""module monitor;
    bit clk,rst,{names},want_hit,want_fail;
    bit [{n-1}:0] failed,hit,bad;
    reg [6:0] traces [0:{len(vectors)-1}];
    integer i;
    {''.join(rules)}
    initial begin
        $readmemb("input.mem",traces);
        for(i=0;i<{len(vectors)};i=i+1) begin
            {{rst,{names},want_hit,want_fail}}=traces[i];
            failed=0; hit=0;
            #5 clk=1;
            #2;
            bad=bad|(hit^{{{n}{{want_hit}}}})|(failed^{{{n}{{want_fail}}}});
            #3 clk=0;
        end
        if (bad!=={n}'b{mask}) $display("DIFF 0 pins %b %b",{n}'b{mask},bad);
        else $display("COMPLETE {len(vectors)}");
        $finish;
    end
endmodule
"""
    return src,('// SVA monitor in source\n','\n'.join(vectors)+'\n',len(vectors))


def examples(folder,pins):
    entries = wave.index()
    groups = defaultdict(list)
    for job,d in study.documents(folder,entries,pins,wave):
        audit = d['audit']
        if not audit['submitted']:
            continue
        p = entries[job['config']][3]
        require(audit['source']==fingerprint(d['submission']),'Edited candidate')
        try:
            r = engine.parse(p,d['submission'].encode())
        except ValueError:
            require(audit['reward'] is None,'Invalid binary decision')
            continue
        require(audit['reward'] in (0,1),'Missing outcome')
        groups[p.name].append((r,audit['reward'],dict(trial=job['trial'],source=audit['source'])))
    for p in wave.host.objects():
        group = groups[p.name]
        if not group:
            continue
        controls = [(engine.parse(p,p.source(k).encode()),int(k=='alternate'),k)
                    for k in ('alternate','direct','rewrite')]
        src,mat = assemble(p,controls+group)
        info = dict(task=p.name,control='response',spec=fingerprint(p.spec()),source=fingerprint(src),
                    bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),length=mat[2],
                    members=[x for _,_,x in group])
        yield info,mat,src


def verify(info,result):
    wave.host.verify(info,result)
