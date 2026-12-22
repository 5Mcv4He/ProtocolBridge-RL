"""Host-side SWD capture. Only the response slice is modeled."""
from dataclasses import dataclass
from task_families.transaction_paths.design import Contract,decl,require

STARTS = ('design','scaffold','shared')
LEGAL = ('parallel','serial')
RULES = {'swd':('short','padded')}


@dataclass(frozen=True)
class Collector(Contract):
    def __post_init__(self):
        require(self.mode in RULES[self.family],'Unknown response discipline')

    @property
    def name(self):
        return f"collector_{self.mode}_{'monitor' if self.observer else 'device'}_v1"

    @property
    def inputs(self):
        return [(1,'rst'),(1,'park'),(1,'owned'),(1,'line_bit')]

    @property
    def outputs(self):
        return [(1,'done'),(1,'retry'),(1,'error'),(32,'word_out')]

    def spec(self):
        timing = ('For every non-OK ACK, the return gap is at offset 5.'
                  if self.mode=='short' else
                  'For every non-OK ACK, require owned high for 33 ignored pad bits at offsets '
                  '5..37 inclusive. The return gap is at offset 38. Do not parity-check padding.')
        role = ('Check the host collector. Drive bad iff any got_* differs from the required '
                'outputs, even during reset. Never derive state from those observations.'
                if self.observer else 'Implement the host collector.')
        return f"""{role}
A local SWD read adapter accepts a decoded request Park marker when idle
(offset 0). Ignore park while occupied, including the return gap. Resume
at the next tick. All inputs are binary and arbitrary. Sample inputs and
outputs immediately before each positive edge. Synchronous rst wins even
on completion, cancels everything, returns idle and clears all device
outputs. The first tick has rst asserted.
At offset 1 and at the return gap, the target must release (owned=0).
At offsets 2..4 require owned=1 and assemble the ACK from line_bit LSB first.
Even on a drive error use the sampled ACK to determine length.
ACK 1 (OK) requires owned high for 32 data bits LSB first at 5..36 and
their XOR parity at 37. Return gap at 38. {timing}
Only the specified ownership checks apply. Ignore line_bit in gaps.
Pulse done exactly at the return gap. At that tick set error for any
ownership violation, data parity error, or ACK other than 1 or 2.
Otherwise assert retry for ACK 2 (WAIT), or deliver the word for ACK 1.
All outputs not asserted above must be zero, including word_out on error
or retry. Faults do not cause early completion.
Deliver target.sv, one synthesizable ASCII SystemVerilog module up to
24000 bytes with these ordered ports. No loops, macros, functions, tasks,
hierarchy, initialization, delays, generate or system calls.
{self.header}endmodule
"""

    def source(self,k):
        require(k in STARTS+LEGAL+('opposite',),'Unknown start')
        if k=='opposite':
            return peer(self).source('parallel')
        head = self.header
        if k=='design':
            return head+'endmodule\n'
        if self.observer:
            head += ''.join(decl('',w,n).strip()+';\n' for w,n in self.outputs)
        head += """logic [5:0] offset;
logic [2:0] ack;
logic [31:0] payload;
logic failed;
"""
        if k=='scaffold':
            return head+'endmodule\n'
        gap = '(offset==38 || (offset==5 && ack!=1))' if self.mode=='short' else '(offset==38)'
        parity = '(offset==37 && ack==1 && line_bit!=(^payload))'
        load = 'payload[offset-5] <= line_bit;'
        if k=='serial':
            head += 'logic accum;\n'
            parity = '(offset==37 && ack==1 && line_bit!=accum)'
            load = 'begin payload <= {line_bit,payload[31:1]}; accum <= accum ^ line_bit; end'
        if k=='shared':
            gap = '(offset==38 || (offset==5 && ack==2))'
            parity = "1'b0"
        init = 'accum<=0;' if k=='serial' else ''
        head += f"""assign done = !rst && {gap};
assign error = done && (failed || owned || (ack!=1 && ack!=2));
assign retry = done && !error && ack==2;
assign word_out = done && !error && ack==1 ? payload : 0;
always @(posedge clk) begin
  if (rst || done) begin
    offset<=0; failed<=0; ack<=0; payload<=0; {init}
  end else if (offset==0) begin
    if (park) offset<=1;
  end else begin
    offset<=offset+1;
    if (offset>=2 && offset<=4) ack[offset-2]<=line_bit;
    if (offset>=5 && offset<=36) {load}
    if ((offset==1 && owned) || (offset>=2 && !owned) || {parity}) failed<=1;
  end
end
"""
        if self.observer:
            head += 'assign bad = '+' || '.join(f'(got_{n} != {n})' for w,n in self.outputs)+';\n'
        return head+'endmodule\n'


def objects():
    for mode in RULES['swd']:
        for obs in (False,True):
            yield Collector('swd',mode,obs)


def peer(p):
    return Collector('swd','short' if p.mode=='padded' else 'padded',p.observer)
