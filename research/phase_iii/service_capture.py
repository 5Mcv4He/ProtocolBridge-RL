"""Translate independently decoded LIN traffic to replayable service-edge observations."""
from itertools import product

from task_families.lin_service import controls, verify
from research.phase_ii.audit import require, fingerprint
from . import lin


def events(frames, subscriber):
    """A real delivery followed by a post-capture checksum challenge at the same ID."""
    seen = set()
    for f in frames:
        require(1<=len(f.payload)<=8 and 0<=f.publisher<=2, 'Not a service frame')
        pid = lin.protected(f.identifier)
        require(lin.enhanced(pid,f.payload)==f.checksum,'Unconfirmed payload')
        for checksum in (f.checksum, f.checksum^1):
            folded = pid+sum(f.payload)+checksum
            while folded>255:
                folded = (folded&255)+(folded>>8)
            good = int(folded==255)
            require(good==(checksum==f.checksum),'Invalid checksum control')
            selected = int(f.publisher==subscriber)
            seen.add((selected,good))
            yield selected,good
    require(len(seen)==4, 'Missing selected or foreign traffic')


def service_rows(c,frames):
    """The frame metadata is observed. Local client inputs are independently varied."""
    for selected,good in events(frames,1):
        for x,y,z in product((0,1),repeat=3):
            if c.kind=='mailbox':
                # active completion, storage initially valid=x; clear alongside drain
                yield 0,x,y,1,selected,good,z,y
            elif c.kind=='reply':
                # attempt simultaneous offer and retirement of a preceding snapshot
                yield 0,x,y,1,selected,1,good,z
            else:
                yield 0,x,y,z,1,selected,good,x


def crossed(c,frames):
    """Vary reset and independent client state for every decoded event."""
    for selected,good in events(frames,1):
        for reset,x,y,z,u in product((0,1),repeat=5):
            if c.kind=='mailbox':
                yield reset,x,y,1,selected,good,z,u
            elif c.kind=='reply':
                yield reset,x,y,u,selected,1,good,z
            else:
                yield reset,x,y,z,1,selected,good,u


def replay(c,frames,label,prefix=None,*,independent=False):
    rows = list((crossed if independent else service_rows)(c,frames))
    require(len(rows)>0,'No activity')
    # Independent Python model vs the compiled controller (no HDL reference here).
    words = ''.join(f'{(verify.code(b)<<3)+verify.code(c.expected(b)):03x}\n' for b in rows)
    tb = f"""module monitor;
reg [10:0] vectors[0:{len(rows)-1}];
reg [7:0] pins;
wire [2:0] got;
policy dut(pins[7],pins[6],pins[5],pins[4],pins[3],pins[2],pins[1],pins[0],
           got[2],got[1],got[0]);
integer i;
initial begin
 $readmemh("input.mem",vectors);
 for (i=0;i<{len(rows)};i=i+1) begin
  pins=vectors[i][10:3]; #1;
  if (got!==vectors[i][2:0]) begin
   $display("DIFF %0d service %h %h",i,vectors[i][2:0],got);
   $finish;
  end
 end
 $display("COMPLETE {len(rows)}"); $finish;
end
endmodule
"""
    program = controls.program(c,label).encode()
    tree = verify.logic.parse(program,c.inputs,c.outputs)
    rtl = verify.circuit(c,tree)
    obs = verify.challenge.simulate(prefix,(tb,words,len(rows)),rtl)
    expected = verify.errors(c,program)
    first = next((j for j,bits in enumerate(rows) if verify.code(bits) in expected),None)
    if first is None:
        require(obs['status']=='pass' and obs['observations']==len(rows),'Incomplete replay')
    else:
        want,got = expected[verify.code(rows[first])]
        require(obs['status']=='counterexample' and obs['index']==first and obs['check']=='service'
                and (obs['expected'],obs['actual'])==(str(verify.code(want)),str(verify.code(got))),
                'Unexpected failure')
    return dict(contract=c.name,control=label,vectors=fingerprint(words),rtl=fingerprint(rtl),
                bench=fingerprint(tb),distinct=len(set(rows)),steps=len(rows),observation=obs)
