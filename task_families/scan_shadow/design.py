"""Two shadow registers with scan and concurrent host access."""
from dataclasses import dataclass
from itertools import product

from research.phase_iv import scan_wire
from research.phase_ii.audit import require

HEADER = """module target(
 input wire clk, rst, compact, input wire [1:0] phase, op,
 input wire pin, choose, input wire [15:0] mask,
 input wire host_we, host_sel, input wire [15:0] host_data,
 output reg valid, serial, output reg [15:0] a, b
);"""
LEGAL = ('reference','parallel')
FAULTS = ('sample','owner','collision','mask_time','early','paired')


@dataclass(frozen=True)
class Target:
    host_wins: bool
    snapshot: bool
    clear: bool

    @property
    def name(self):
        return 'scan_'+'_'.join(('host' if self.host_wins else 'shift',
                                 'capture' if self.snapshot else 'update',
                                 'w1c' if self.clear else 'rw'))

    def spec(self,mode):
        bits = ('clear each masked bit whose shifted bit is 1, preserving every other bit'
                if self.clear else 'write shifted data into the masked bits and keep all other bits')
        priority = ('the entire host write wins' if self.host_wins else
                    'ignore the host write entirely, even outside the mask')
        when = 'CAPTURE' if self.snapshot else 'UPDATE'
        action = 'Implement' if mode=='design' else 'Repair'
        return f"""{action} a scan target with two host-accessible 16-bit live registers.

{HEADER}

A fixed decoder supplies op (0 idle/pause, 1 CAPTURE, 2 SHIFT, 3 UPDATE).
All outputs are registered on rising edges. Synchronous active high rst clears
all state and outputs with priority over everything, discarding partial scans.
A logical operation is one edge (compact=0, phase=0), or three consecutive edges
(compact=1, phase 0,1,2, with compact stable). After reset restart at phase 0.
Transport can change between logical operations. op is valid only on the LAST
edge of the operation. Other op values must have no effect. For SHIFT, the new
input bit is pin in direct mode, or the complement of pin sampled at phase 0
of that operation in compact mode. Other pin values are arbitrary.

Each scan starts with CAPTURE, followed by zero or more SHIFT or pause operations,
then UPDATE. Idle cycles are also allowed between scans. CAPTURE copies the
pre-edge value of register a (choose=0) or b (choose=1) into a 16-bit shift
register. Retain this target until UPDATE even if choose changes. Each SHIFT
returns the previous low bit on serial and asserts valid for that last edge,
then shifts right, inserting the input bit at bit 15. Every physical edge
other than such a SHIFT drives valid=serial=0. Do not shift during pauses.
UPDATE modifies the retained live register using its pre-edge value. Use mask
sampled on the final edge of {when}. For scan writes, {bits}.

Separately, host_we writes the full host_data to host_sel (0 a, 1 b) on ANY
physical edge, without changing what was captured or shifted. Writes to
different registers both happen. On the same register at UPDATE, {priority}.
No other live register changes are permitted. Never depend on unused inputs.

Submit one synthesizable ANSI SystemVerilog module with these ports in order.
Wire, logic and reg declarations may be regrouped. Up to 24000 ASCII bytes.
Use only direct RTL, no hierarchy, submodules, loops, user functions, tasks,
generate, typedef, delays, initial/final, system calls, directives, escaped names,
assertions, primitives, attributes, packages or simulation controls. Use
always, always_ff or always_comb, continuous assignments, expressions, if or case.
"""
    def program(self,label):
        if label=='design':
            return HEADER+'\nendmodule\n'
        require(label in LEGAL+FAULTS,'Unknown variant')
        host_first = self.host_wins ^ (label in ('collision','paired'))
        snapshot = self.snapshot ^ (label=='mask_time')
        target = 'choose' if label in ('owner','paired') else 'dest'
        shift = 'pin' if label=='sample' else '(compact ? incoming : pin)'
        end = "phase==1" if label=='early' else "phase==2"
        m = 'captured' if snapshot else 'mask'
        parallel = label=='parallel'
        def update(key):
            old = key
            if self.clear:
                return f'{old} & ~({m} & data)'
            return f'{old} ^ (({old} ^ data) & {m})' if parallel else f'({old} & ~{m}) | (data & {m})'
        def write(key):
            sel = int(key=='b')
            options = [(f'host_we && host_sel=={sel}', 'host_data'),
                       (f'done && op==3 && {target}=={sel}',update(key))]
            if not host_first:
                options.reverse()
            (x,y),(u,z) = options
            if parallel:
                return f'    {key} <= {x} ? {y} : ({u} ? ({z}) : {key});'
            return f'    if ({x}) {key} <= {y};\n    else if ({u}) {key} <= {z};'
        move = f'(data>>1) | ({{{shift},15\'b0}})' if parallel else f'{{{shift},data[15:1]}}'
        return HEADER+f"""
 reg dest,incoming;
 reg [15:0] captured,data;
 wire done = !compact || {end};
 always @(posedge clk) begin
   if (rst) begin
    a<=0; b<=0; data<=0; captured<=0; dest<=0;
    valid<=0; serial<=0; incoming<=0;
   end else begin
    if (phase==0) incoming<=~pin;
    valid<=done && op==2;
    serial<=done && op==2 && data[0];
    if (done && op==1) begin
      captured<=mask; dest<=choose; data<=choose ? b : a;
    end
    if (done && op==2) data<={move};
{write('a')}
{write('b')}
   end
 end
endmodule
"""


def targets():
    scan_wire.audit(scan_wire.json.loads((scan_wire.ROOT/'scan.json').read_text()))
    for flags in product((False,True),repeat=3):
        yield Target(*flags)
