"""Check source/receiver agreement despite a stalled display pipeline."""
from dataclasses import dataclass
from itertools import product
from research.phase_iv import pixel_wire
from research.phase_ii.audit import require

HEADER = """module checker_dpi(
 input wire clk,rst,ce,wide,
 input wire sv,sh,se, input wire [23:0] src,
 input wire known,dv,dh,de, input wire [23:0] dst,
 output reg [2:0] bad, output reg fresh
);"""
LEGAL = ('priority','parallel')
FAULTS = ('stalls','lane','sync','idle','history','dual')


@dataclass(frozen=True)
class Display:
    depth: int
    adaptive: bool
    per_kind: bool

    @property
    def name(self):
        return 'dpi_%d_%s_%s'%(self.depth,'line' if self.adaptive else 'full',
                                 'kind' if self.per_kind else 'any')

    def spec(self,k):
        color = ('Compare 24 bits if the wide input sampled at the first source sample of '
                 'that line was high. Otherwise compare only bits 15:0. wide can change mid-line.'
                 if self.adaptive else 'Compare all 24 bits. Ignore wide.')
        report = ('Assert fresh if at least one asserted bad bit has not yet been reported '
                  'in this line. Each class is independent.'
                  if self.per_kind else 'Assert fresh only on the first nonzero bad in each line.')
        job = 'Write' if k=='design' else 'Repair'
        return f"""{job} a synthesizable online monitor for a pipelined display link.
{HEADER}

At every rising edge register bad and fresh. Synchronous active high rst clears
outputs and forgets all history, even during stalls. A sample exists only when
ce=1. During ce=0 ignore all inputs except reset, freeze the pipeline and error
history, and drive both outputs zero. At sample i (starting at 0), compare
the receiver PRESENT NOW to source sample i-{self.depth}. During the first
{self.depth} samples after reset drive both outputs zero. There is no implicit
delay other than this sample offset. The outputs for a comparison must be
visible immediately after its edge.

Source controls are vertical sync sv, horizontal sync sh and pixel enable se.
Signals dv,dh,de are the corresponding receiver observations. known=0 means
receiver vertical sync is unresolved. Source sample 0 starts a line. Each
subsequent sh falling edge (1 to 0 in consecutive source samples) starts
a line. A line includes that sample and ends before the next line. Use
the line of the COMPARED source sample, never the receiver or current source.
{color}

For each comparison set bad[2] on !known or either sync mismatch. Set bad[1]
on pixel enable mismatch. Set bad[0] on unequal compared pixel data ONLY
when both enables are high. All three checks are independent, even during
sync errors. Nonviolated bits are zero. {report} The first comparison of a
new line already belongs to that line. No other case may assert fresh.

All binary input combinations are permitted, including short lines, arbitrary
blanking values, pauses during active video and simultaneous faults.
Submit just one synthesizable ANSI module in the indicated port order.
Use wire, reg or logic ports. Use only continuous assignments, always,
always_comb or always_ff, expressions, if or case and fixed storage. No loops,
generate, typedefs, attributes, hierarchy, submodules, directives, tasks,
functions, escaped names, delays, system calls, assertions or initialization.
Maximum 24000 ASCII bytes.
"""

    def program(self,k):
        require(k in LEGAL+FAULTS+('design',),'Unknown variant')
        if k=='design':
            return HEADER+'\nendmodule\n'
        shift = '1\'b1' if k in ('stalls','dual') else 'ce'
        wide = ('wide' if k in ('lane','dual') else 'w') if self.adaptive else (
            "1'b0" if k in ('lane','dual') else "1'b1")
        vs = '' if k=='sync' else '!known || '
        active = 'en || de' if k=='idle' else 'en && de'
        scope = self.per_kind ^ (k=='history')
        fresh = '|(flags & ~old)' if scope else '(|flags) && !(|old)'
        px = f"({wide} ? (data!=dst) : (data[15:0]!=dst[15:0]))"
        if k=='parallel':
            px = f"(|((data^dst) & ({wide} ? 24'hffffff : 24'h00ffff)))"
        stages = ['p0','p1'][:self.depth]
        init = ' '.join(f'{x}<=0;' for x in stages)
        advance = 'p1<=p0;' if self.depth==2 else ''
        return HEADER+f"""
 reg [29:0] {','.join(stages)};
 reg sampled, prev_h, fmt;
 reg [2:0] seen;
 wire first = !sampled || (prev_h && !sh);
 wire ready, start_line, w, v, h, en;
 wire [23:0] data;
 assign {{ready,start_line,w,v,h,en,data}} = {stages[-1]};
 wire [2:0] flags = {{({vs}v!=dv || h!=dh),en!=de,({active}) && {px}}};
 wire [2:0] old = start_line ? 3'b0 : seen;
 always @(posedge clk) begin
   if(rst) begin
     {init}
     sampled<=0; prev_h<=0; fmt<=0; seen<=0; bad<=0; fresh<=0;
   end else begin
     if({shift}) begin
       prev_h<=sh; sampled<=1;
       if(first) fmt<=wide;
       p0<={{1'b1,first,first ? wide : fmt,sv,sh,se,src}};
       {advance}
     end
     if(ce && ready) begin
       bad<=flags; fresh<={fresh}; seen<=old|flags;
     end else begin bad<=0; fresh<=0; end
   end
 end
endmodule
"""


def targets():
    pixel_wire.audit(pixel_wire.json.loads((pixel_wire.ROOT/'display.json').read_text()))
    for d in product((1,2),(False,True),(False,True)):
        yield Display(*d)
