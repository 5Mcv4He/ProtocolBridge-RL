"""Finite synchronous channels. A design and an observer share one transaction contract."""
from dataclasses import dataclass
from research.phase_ii.audit import require

STARTS = ('design','scaffold','accept','ordering','compound')
LEGAL = ('ring','shift')
FIFO = 'queue'
OWNER = 'router_ownership'


def decl(direction, width, name):
    bits = f'[{width-1}:0] ' if width>1 else ''
    return f'{direction} logic {bits}{name}'


@dataclass(frozen=True)
class Contract:
    family: str
    mode: str
    observer: bool

    def __post_init__(self):
        require(self.mode in {FIFO:('stored','fallthrough'), OWNER:('priority','rotate')}[self.family],
                'Unknown channel contract')

    @property
    def name(self):
        return f"{self.family}_{self.mode}_{'scoreboard' if self.observer else 'design'}_v1"

    @property
    def inputs(self):
        if self.family==FIFO:
            return [(1,'rst'),(1,'flush'),(1,'push'),(1,'pop'),(8,'din')]
        return [(1,'rst'),(2,'request'),(4,'tag0'),(4,'tag1'),(1,'grant'),
                (1,'reply'),(8,'data'),(2,'take')]

    @property
    def outputs(self):
        if self.family==FIFO:
            return [(1,'enqueued'),(1,'dequeued'),(8,'dout'),(2,'level')]
        return [(2,'issued'),(2,'valid'),(4,'tag'),(8,'payload'),(1,'retire'),(2,'level')]

    @property
    def header(self):
        sig = ['input logic clk']+[decl('input',w,k) for w,k in self.inputs]
        if self.observer:
            sig += [decl('input',w,'got_'+k) for w,k in self.outputs]+['output logic bad']
        else:
            sig += [decl('output',w,k) for w,k in self.outputs]
        return 'module target(\n  '+',\n  '.join(sig)+'\n);\n'

    def spec(self):
        if self.family==FIFO:
            empty = ('On empty push+pop accept both and return din immediately, leaving level zero.'
                     if self.mode=='fallthrough' else
                     'On empty push+pop accept only the push. The byte becomes visible next cycle.')
            rule = f"""Three-entry byte FIFO. A push requests one insertion. A pop requests
one removal. enqueued/dequeued indicate acceptance in this cycle. A push
is accepted if space exists or a stored byte is being removed this cycle.
A pop normally requires a stored byte. {empty}
dout is the oldest stored byte on a successful pop, except for the stated
empty bypass. Drive zero on any unsuccessful pop. At full exchange return
the old head, append din and retain the two other bytes in order. flush
has the same priority and effect as reset."""
        else:
            arb = ('Grant a tie to requester 0 on reset release. After every issue, including a solo one, '
                   'the other requester becomes preferred until another issue.'
                   if self.mode=='rotate' else 'Always grant a tie to requester 0.')
            rule = f"""Two clients share a downstream unit with three outstanding slots.
request[i] offers tagi for this cycle only. issued is a one-hot acceptance
mask, or zero. Only issue when grant is high and at least one slot is free
or freed this cycle. Issue one offered request if possible. {arb}
Replies are ordered. When reply and a prior outstanding request exist,
valid is one-hot for its original owner, tag is its captured four-bit tag,
and payload equals data, even when stalled. retire is high exactly if the
selected client also asserts take[i]. A stall keeps the head and consumes
capacity. A grant alone never retires an entry. With no eligible reply,
valid, tag, payload and retire are zero. Ignore a reply on an empty queue
even at simultaneous issue. Retire before appending any new issue. No
client or response identity may be inferred from live request pins.
This is a cycle-offer interface. All input tuples are legal each cycle,
including withdrawn reply offers. Withdrawal never cancels the head."""
        job = ('Implement an independent scoreboard. got_* are observed outputs and can be '
               'arbitrarily wrong. Drive bad high exactly on each cycle with any mismatch, '
               'including reset. Update expected state only from the true inputs. Never '
               'trust observed levels, handshakes or payloads.' if self.observer else
               'Implement the complete device. Drive every output each cycle.')
        return f"""# {self.family} / {self.mode}

{job}

{rule}

Inputs and all outputs are sampled just BEFORE each rising edge of clk.
level is occupancy before the edge. Commit state changes at the edge.
Synchronous active-high rst overrides all inputs, forces every expected
device output (including level) to zero during reset and clears all history
at the edge. The first sampled cycle has rst high.

Deliver target.sv with this ordered ANSI interface. Use one synthesizable
SystemVerilog module, ASCII, at most 24000 bytes. Use explicit state, no
loops, generates, functions, tasks, typedefs, macros, system calls, delays,
hierarchical names, extra modules, initialization or external files.
{self.header}endmodule
"""

    def source(self, variant):
        require(variant in STARTS+LEGAL,'Unexpected source variant')
        if variant=='design':
            return self.header+'endmodule\n'
        fifo = self.family==FIFO
        w = 8 if fifo else 5
        shift = variant=='shift'
        fault1 = variant in ('accept','compound')
        fault2 = variant in ('ordering','compound')
        text = self.header
        if self.observer:
            text += ''.join(decl('',n,k).strip()+';\n' for n,k in self.outputs)
        text += f"""logic [1:0] count;
logic [{w-1}:0] incoming, front;
logic put, get, clear;
"""
        if fifo:
            text += 'assign clear = rst || flush;\n'
        else:
            text += 'assign clear = rst;\nlogic prefer, owner;\n'
        text += store(w,shift,fault2)
        if variant=='scaffold':
            return text+'// Complete the combinational decisions and output logic.\nendmodule\n'
        space = 'count < 3' if fault1 else '(count < 3 || get)'
        text += 'assign level = clear ? 0 : count;\n'
        if fifo:
            bypass = "push" if self.mode=='fallthrough' else "1'b0"
            text += f"""assign incoming = din;
assign get = !clear && pop && (count != 0 || {bypass});
assign put = !clear && push && {space};
assign enqueued = put;
assign dequeued = get;
assign dout = get ? (count == 0 ? din : front) : 0;
"""
        else:
            prefer = 'prefer' if self.mode=='rotate' else "1'b0"
            text += f"""assign owner = request[1] && (!request[0] || {prefer});
assign incoming = {{owner,owner ? tag1 : tag0}};
assign put = !clear && grant && (|request) && {space};
assign issued = !put ? 0 : owner ? 2 : 1;
assign valid = !clear && reply && count != 0 ? (front[4] ? 2 : 1) : 0;
assign get = |(valid & take);
assign retire = get;
assign tag = |valid ? front[3:0] : 0;
assign payload = |valid ? data : 0;
always @(posedge clk)
    if (clear) prefer <= 0;
    else if (put) prefer <= !owner;
"""
        if self.observer:
            text += 'assign bad = '+' || '.join(f'({k} != got_{k})' for _,k in self.outputs)+';\n'
        return text+'endmodule\n'


def store(w,shift,fault):
    # Count-neutral bypass on an empty FIFO may advance both ring pointers.
    common = """always @(posedge clk) begin
    if (clear) count <= 0;
    else if (put && !get) count <= count + 1;
    else if (get && !put) count <= count - 1;
end
"""
    if shift:
        return common+f"""logic [{w-1}:0] a,b,c;
assign front = a;
always @(posedge clk) if (!clear) begin
    if (get) begin a <= b; b <= c; end
    if (put) begin
        case (count - get)
          0: a <= incoming;
          1: b <= incoming;
          2: c <= incoming;
        endcase
    end
end
"""
    advance = "rd == 2 ? 1 : rd + 1" if fault else "rd == 2 ? 0 : rd + 1"
    return common+f"""logic [{w-1}:0] memory [0:2];
logic [1:0] rd, wr;
assign front = memory[rd];
always @(posedge clk) begin
    if (clear) begin rd <= 0; wr <= 0; end
    else begin
        if (put) begin memory[wr] <= incoming; wr <= wr == 2 ? 0 : wr + 1; end
        if (get) rd <= {advance};
    end
end
"""


def objects():
    for family,modes in [(FIFO,('stored','fallthrough')),(OWNER,('priority','rotate'))]:
        for mode in modes:
            for observer in (False,True):
                yield Contract(family,mode,observer)
