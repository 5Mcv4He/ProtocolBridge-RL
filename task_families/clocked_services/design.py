"""Generate a pin-level peripheral and an independently stateful observer."""
from dataclasses import dataclass
from task_families.transaction_paths.design import Contract as Pins, decl
from research.phase_ii.audit import require

STARTS = ('design','scaffold','capture','release','compound')
LEGAL = ('primary','alternate')
UART = 'uart_spool'
BUS = 'bus_controller'
MODES = {UART:('eight_n_one','eight_e_one'),BUS:('direct','posted')}
SERIAL = """Transmit a buffered byte stream. put offers din. accept means this
offer is accepted during this cycle. There is one pending slot besides the
active frame. If idle with a pending slot, launch that byte regardless of
tick. Show launch=1 during the decision cycle and remove it at the edge.
Accept a put if the slot is empty or is being launched. A simultaneous
put replaces the launching byte in the pending slot, never in the frame.
A new byte cannot bypass an empty slot. pending describes the old slot.
busy describes the old active frame. No launch while busy, even on the
last bit. tx is high when idle. Starting AFTER the launch edge present
one low start bit, eight data bits least significant first, PARITYone high
stop bit. Only tick while busy consumes a bit. A paused frame holds its
bit, and a tick during idle never skips a start bit. abort cancels both
the frame and pending byte and has the same priority and effect as rst.
During abort or reset drive tx high and all other outputs low."""
REGISTER = """Control two byte-addressed 16-bit registers at offsets 0 and 2.
A request is accepted iff select and !enable, sampled at a rising edge
while idle. Capture addr, wr, wd and both byte strobes then. Ignore idle
access phases and all subsequent changes to address and control pins
until the next setup is accepted. While pending, dropping select cancels
the request with no side effect. Otherwise complete at the first edge
with enable and allow both high. ready is high exactly for that completion
cycle. An address other than 0 or 2 is illegal: signal err on completion
only and never change state. For a legal read, rd returns the selected
pre-edge value only on completion. Otherwise rd=0. A legal write replaces
the bytes selected by strb (bit 0 for low, bit 1 for high). APPLY
r0 and r1 always expose the stored register values before the edge.
Synchronous reset clears all history and forces every output to zero
immediately while high. Treat each input as unconstrained, including
a setup held for multiple cycles. This is a local register interface
with explicit cancellation, not a claim about bus protocol legality."""


@dataclass(frozen=True)
class Service(Pins):
    def __post_init__(self):
        require(self.mode in MODES[self.family],'Unrecognized peripheral')

    @property
    def inputs(self):
        if self.family==UART:
            return [(1,'rst'),(1,'abort'),(1,'put'),(8,'din'),(1,'tick')]
        return [(1,'rst'),(1,'select'),(1,'enable'),(1,'allow'),(2,'addr'),
                (1,'wr'),(16,'wd'),(2,'strb')]

    @property
    def outputs(self):
        if self.family==UART:
            return [(1,k) for k in ['accept','launch','pending','busy','tx']]
        return [(1,'ready'),(1,'err'),(16,'rd'),(16,'r0'),(16,'r1')]

    def spec(self):
        if self.family==UART:
            rule = SERIAL.replace('PARITY','one even parity bit (XOR of all data bits), ' if self.mode=='eight_e_one' else '')
        else:
            rule = REGISTER.replace('APPLY','Apply the write on the completion edge.' if self.mode=='direct'
                     else 'Apply the write one rising edge AFTER completion, even during a new setup or idle. Reset discards an unapplied write.')
        job = ('Write a scoreboard. Each got_* is a possibly corrupted copy of the expected '
               'output. Drive bad high exactly for cycles with any mismatch, including reset. '
               'Use only true inputs to advance the reference state.' if self.observer
               else 'Implement all device outputs.')
        return f"""# {self.family} / {self.mode}

{job}
Sample all inputs and outputs just BEFORE each rising edge of clk. State
changes take effect at the edge. First sample has rst high. rst is active
high and overrides all inputs. All input combinations may occur each cycle.

{rule}

Submit target.sv as one synthesizable ASCII SystemVerilog module of at
most 24000 bytes with this ordered ANSI interface. No initialization,
loops, tasks, functions, generates, macros, system calls, delays, external
files, typedefs, hierarchy or additional modules.
{self.header}endmodule
"""

    def source(self,k):
        require(k in STARTS+LEGAL,'Unsupported start')
        if k=='design':
            return self.header+'endmodule\n'
        body = self.header
        if self.observer:
            body += ''.join(decl('',n,x).strip()+';\n' for n,x in self.outputs)
        gen = spool if self.family==UART else registers
        body += gen(self.mode,k=='alternate',k in ('capture','compound'),
                    k in ('release','compound'),k=='scaffold')
        if self.observer:
            body += 'assign bad = '+' || '.join(f'(got_{x} != {x})' for n,x in self.outputs)+';\n'
        return body+'endmodule\n'


def spool(mode,alt,capture,release,scaffold):
    parity = mode=='eight_e_one'
    n = 11 if parity else 10
    frame = ("{1'b1, " + ('^saved, ' if parity else '') +
             ('din' if capture else 'saved') + ", 1'b0}")
    b = """logic full, clear;
logic [7:0] saved;
logic [3:0] left;
assign clear = rst || abort;
assign pending = !clear && full;
assign busy = !clear && left != 0;
assign launch = pending && !busy;
assign accept = !clear && put && (!full || launch);
always @(posedge clk) begin
    if (clear) full <= 0;
    else if (accept) begin
        full <= 1;
        saved <= din;
    end else if (launch) full <= 0;
end
"""
    if scaffold:
        return b+'// Add frame state, bit advances and the tx output.\n'
    b += f"""logic [{n-1}:0] frame;
assign tx = busy ? frame[{'%d-left'%n if alt else '0'}] : 1;
always @(posedge clk) begin
    if (clear) left <= 0;
    else if (launch) begin
        frame <= {frame};
        left <= {n};
    end else if (busy{' && tick' if not release else ''}) begin
        left <= left - 1;
"""
    if not alt:
        b += '        frame <= frame >> 1;\n'
    return b+'    end\nend\n'


def registers(mode,alt,capture,release,scaffold):
    b = """logic active, write_q;
logic [1:0] offset, lanes;
logic [15:0] value, a, b;
assign r0 = rst ? 0 : a;
assign r1 = rst ? 0 : b;
always @(posedge clk) begin
    if (rst) active <= 0;
    else if (!active && select && !enable) begin
        active <= 1;
        offset <= addr;
        write_q <= wr;
        value <= wd;
        lanes <= strb;
    end else if (!select || ready) active <= 0;
end
"""
    if scaffold:
        return b+'// Add completion, reads, byte merge and register updates.\n'
    b += f"""assign ready = !rst && active && select && enable{' && allow' if not release else ''};
assign err = ready && offset[0];
assign rd = ready && !err && !write_q ? (offset[1] ? b : a) : 0;
logic commit;
logic [15:0] mask;
assign commit = ready && !err && write_q;
assign mask = {{{{8{{LANE[1]}}}},{{8{{LANE[0]}}}}}};
""".replace('LANE','strb' if capture else 'lanes')
    if mode=='posted':
        b += """logic delay_q, target_q;
logic [15:0] keep, data_q;
always @(posedge clk) begin
    delay_q <= !rst && commit;
    target_q <= offset[1];
    keep <= mask;
    data_q <= value;
end
"""
        we,sel,mask,data = 'delay_q','target_q','keep','data_q'
    else:
        we,sel,mask,data = 'commit','offset[1]','mask','value'
    b += 'always @(posedge clk) begin\n    if (rst) begin a <= 0; b <= 0; end\n'
    for name,op in [('a','!'),('b','')]:
        b += f'    else if ({we} && {op}{sel}) begin\n'
        if alt:
            for lane in ('7:0','15:8'):
                b += f'        if ({mask}[{lane}]) {name}[{lane}] <= {data}[{lane}];\n'
        else:
            b += f'        {name} <= ({name} & ~{mask}) | ({data} & {mask});\n'
        b += '    end\n'
    return b+'end\n'


def objects():
    for family,modes in MODES.items():
        for mode in modes:
            for observer in (False,True):
                yield Service(family,mode,observer)
