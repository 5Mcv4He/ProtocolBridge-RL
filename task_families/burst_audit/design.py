"""Build synthesizable write-history scoreboards with overlapping read snapshots."""
from dataclasses import dataclass
from itertools import product

from research.phase_iv import dram_wire
from research.phase_ii.audit import require

HEADER = """module witness(
 input wire clk,rst,flush,clear,
 input wire wc,wa,wv, input wire [31:0] wd, input wire [3:0] mask,
 input wire rc,ra,rv, input wire [31:0] rd,
 output reg writing,reading,
 output reg [3:0] checked,wrong,
 output reg seen
);"""

LEGAL = ('parallel','linear')
FAULTS = ('redirect','skip','stale','race','priority','dual')


@dataclass(frozen=True)
class Profile:
    bypass: bool
    forget: bool
    dominant: bool

    @property
    def name(self):
        return 'audit_%s_%s_%s'%('new' if self.bypass else 'old',
            'external' if self.forget else 'local','clear' if self.dominant else 'event')

    def spec(self,label):
        return f"""{'Implement' if label=='design' else 'Repair'} a four-beat memory data scoreboard.
{HEADER}
The interface is normalized from observation of a memory controller and PHY.
Do not infer physical DDR timings. All inputs are binary. At every rising
edge update all outputs. The checker never stalls a producer.

There are two locations selected by one address bit. Each has four 32-bit
words, each with four initially unknown bytes. On wc start a write to wa.
On rc take a snapshot of all known bytes and values at ra and start a read.
Writing and reading are independent and may overlap on the same address.
A new command takes precedence over a beat on its own channel, cancels
its unfinished beats and resets that channel's beat index to zero.
Commands themselves never carry data. Earlier writes remain committed.
With no new command, consume one beat only when the channel is active and
its wv or rv respectively is high. Pauses do not advance. Ignore address
outside commands. After four beats, drop the corresponding active flag
(writing or reading) until the next command. Ignore inactive beats.

At each write beat commit all unmasked bytes of wd at the current index.
Lane j uses bits 8*j through 8*j+7. mask[j]=1 leaves that byte unchanged.
At a read command snapshot the location {'after' if self.bypass else 'before'} any write beat on
that same edge. Subsequent writes must not affect this read. On each
accepted read beat, checked indicates which bytes were known for this
beat at snapshot time. wrong indicates which checked bytes differ in rd.
Both vectors are zero on every edge without an accepted read beat.
seen is sticky: set on any new mismatch, clear on clear. If coincident,
{'clear takes precedence' if self.dominant else 'the mismatch takes precedence'}.

Synchronous rst has highest priority and clears outputs and all knowledge.
Next priority flush cancels both channels, ignores commands and beats,
clears all outputs including seen, and {'discards all known data' if self.forget else 'preserves committed bytes'}.
Submit one synthesizable ANSI module with the given ports. Fixed storage,
assignments, arithmetic, if and case are allowed. No loops, tasks, functions,
instances, directives, hierarchy, initial blocks, delays, system calls,
attributes, escaped names, assertions or generate. Max 24000 ASCII bytes.
"""

    def program(self,k):
        if k=='design':
            return HEADER+'\nendmodule\n'
        require(k in LEGAL+FAULTS,'Unknown circuit')
        bypass = self.bypass^(k in ('race','dual'))
        forget = self.forget^(k=='stale')
        priority = self.dominant^(k=='priority')
        addr = 'wa' if k in ('redirect','dual') else 'dest'
        step = 'writing' if k=='skip' else 'put'
        collision = "put && ("+addr+"==ra)" if bypass else "1'b0"
        sticky = '(seen|(|diff)) & ~clear' if priority else '(seen & ~clear) | (|diff)'
        if k=='linear':
            known = "reg [31:0] used;"
            memory = "reg [255:0] mem;"
            src = 'mem[ra*128+:128]'
            valid = 'used[ra*16+:16]'
            wt = f'mem[128*{addr}+32*wi+:32]'
            kt = f'used[16*{addr}+4*wi+:4]'
        else:
            known = 'reg [15:0] used [0:1];'
            memory = 'reg [127:0] mem [0:1];'
            src,valid = 'mem[ra]','used[ra]'
            wt,kt = f'mem[{addr}][32*wi+:32]',f'used[{addr}][4*wi+:4]'
        clr = "used<=0;" if k=='linear' else 'used[0]<=0; used[1]<=0;'
        terms = ','.join(f'rd[{8*i}+:8]!=expected[{8*i}+:8]' for i in (3,2,1,0))
        return HEADER+f"""
 {known}
 {memory}
 reg dest;
 reg [1:0] wi,ri;
 reg [127:0] snap;
 reg [15:0] valid;
 wire put=writing && !wc && wv;
 wire get=reading && !rc && rv;
 wire [3:0] lanes=get ? valid[ri*4+:4] : 4'b0;
 wire [31:0] expected=snap[ri*32+:32];
 wire [3:0] diff=lanes & {{{terms}}};
 wire [31:0] preserve={{{{8{{mask[3]}}}},{{8{{mask[2]}}}},{{8{{mask[1]}}}},{{8{{mask[0]}}}}}};
 wire [31:0] patch=({wt} & preserve) | (wd & ~preserve);
 wire [3:0] bits={kt} | ~mask;
 reg [127:0] image;
 reg [15:0] tags;
 always @* begin
   image={src}; tags={valid};
   if({collision}) begin image[wi*32+:32]=patch; tags[wi*4+:4]=bits; end
 end
 always @(posedge clk) begin
   if(rst || flush) begin
     writing<=0; reading<=0; seen<=0; checked<=0; wrong<=0;
     if({'1' if forget else 'rst'}) begin {clr} end
   end else begin
     checked<=lanes; wrong<=diff; seen<={sticky};
     if(wc) begin dest<=wa; wi<=0; writing<=1; end
     else if({step}) begin wi<=wi+1'b1; writing<=wi!=3; end
     if(put) begin {wt}<=patch; {kt}<=bits; end
     if(rc) begin snap<=image; valid<=tags; ri<=0; reading<=1; end
     else if(get) begin ri<=ri+1'b1; reading<=ri!=3; end
   end
 end
endmodule
"""


def targets():
    for settings in product((False,True),repeat=3):
        yield Profile(*settings)
