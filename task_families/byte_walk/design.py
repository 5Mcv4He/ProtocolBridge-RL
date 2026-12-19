"""32-bit command to byte-wide peripheral bus. Two mapping and fault policies."""
from dataclasses import dataclass

HEADER = """module walk(
 input wire clk,rst,req,wr,input wire [7:0] addr,
 input wire [31:0] data,input wire [3:0] keep,
 input wire ready,err,input wire [7:0] rd,
 output wire sel,en,we,output wire [7:0] pa,pd,
 output reg done,failed,output reg [31:0] result
);
"""
LEGAL = ('indexed','shift')
FAULTS = ('live_address','skip_wait','read_lane','error','compound')


@dataclass(frozen=True)
class Contract:
    reverse: bool
    drain: bool

    @property
    def name(self):
        return 'walk_' + ('reverse' if self.reverse else 'direct') + ('_drain' if self.drain else '_stop')

    def spec(self):
        offset = '3-i' if self.reverse else 'i'
        policy = 'continue all remaining transfers' if self.drain else 'stop after this transfer'
        return f"""Implement a synchronous 32-bit command to byte-wide APB-style controller.
{HEADER}
Inputs are sampled at rising edges. Synchronous rst wins everywhere, cancels
pending work and clears all outputs. Start idle after reset. On req sampled
in idle capture wr, addr (word aligned), data and keep. Ignore req and
all command pins while busy, including the final completion edge.
Process exactly the lanes i with keep[i]=1, in increasing i. For each lane
start setup (sel=1,en=0) immediately after command acceptance or the
previous lane completion, then access (sel=en=1) one cycle later.
Hold access until an edge with ready. Sample err and rd only at that edge.
During setup and access we=wr, pa=addr+({offset}), pd=data[8*i+:8]
for writes or zero for reads. Idle drives sel,en,we,pa,pd zero.
For reads assemble successful bytes into result[8*i+:8]. Failed or
unselected bytes are zero. A write returns zero. On an error {policy}.
After the final completion edge return idle and assert done for one
cycle with result and failed (OR of completed lane errors). An empty
mask completes immediately on acceptance without bus activity. Zero
result and failed whenever done=0. Back-to-back done cycles are legal.
Deliver a single synthesizable module, preserving ports. You may replace
all starting code. Maximum 24000 ASCII bytes. Use ordinary always,
always_ff, always_comb, assign, fixed storage, if and case. No loops,
tasks, functions, hierarchy, directives, attributes, initial blocks,
delays, assertions, system calls, generate or additional modules.
"""

    def program(self, variant):
        if variant == 'design':
            return HEADER + 'endmodule\n'
        if variant not in LEGAL + FAULTS + ('scaffold',):
            raise ValueError('Unknown start')
        base = 'addr' if variant in ('live_address','compound') else 'base'
        lane = "(2'd3-i)" if self.reverse else 'i'
        accept = "1'b1" if variant in ('skip_wait','compound') else 'ready'
        dest = "2'd0" if variant=='read_lane' else 'i'
        bad = "(~err)" if variant=='error' else "err"
        stop = "1'b0" if self.drain else bad
        data = '(payload >> (8*i))' if variant=='shift' else 'payload[8*i+:8]'
        select = ("mask[0] ? 0 : mask[1] ? 1 : mask[2] ? 2 : 3" if variant!='shift'
                  else "(|mask[1:0]) ? {1'b0,~mask[0]} : {1'b1,~mask[2]}")
        read = f"""if (!write && !{bad}) begin
      bytes[8*{dest}+:8]<=rd;
      if(last) result[8*{dest}+:8]<=rd;
     end""" if variant!='scaffold' else '/* TODO collect read bytes including last */'
        return HEADER + f""" reg [3:0] mask;
 reg [7:0] base;
 reg write,access,sticky;
 reg [31:0] payload,bytes;
 wire [1:0] i={select};
 wire [3:0] remain=mask & ~(4'b1<<i);
 wire last=(remain==0) || {stop};
 assign sel=|mask;
 assign en=access;
 assign pa=sel ? {base}+{lane} : 0;
 assign we=sel && write;
 assign pd=we ? {data} : 0;
 always @(posedge clk) begin
   done<=0; failed<=0; result<=0;
   if(rst) begin
     mask<=0; access<=0; sticky<=0; bytes<=0;
     base<=0; payload<=0; write<=0;
   end else if(!sel) begin
     if(req) begin
       mask<=keep; base<=addr; payload<=data; write<=wr;
       sticky<=0; bytes<=0; done<=keep==0;
     end
   end else if(!access) access<=1;
   else if({accept}) begin
     access<=0;
     mask<=last ? 0 : remain;
     sticky<=sticky || {bad};
     if(last) begin done<=1; failed<=sticky || {bad}; result<=bytes; end
     {read}
   end
 end
endmodule
"""


def targets():
    for reverse in (False,True):
        for drain in (False,True):
            yield Contract(reverse,drain)
