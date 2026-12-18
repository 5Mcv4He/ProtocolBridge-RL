"""Finite UART transmit queue. Public material and qualification sources."""
from dataclasses import dataclass
from pathlib import Path
import re

from verifier.independent_formal.campaign import source_policy as restricted
from research.phase_ii.audit import fingerprint, require


@dataclass(frozen=True)
class Spool:
    depth: int
    framing: str
    overflow: str

    def __post_init__(self):
        require(type(self.depth) is int and 2<=self.depth<=4,'Use 2 to 4 waiting slots')
        require(self.framing in ('8n1','8e1') and self.overflow in ('oldest','newest'),
                'Unsupported frame or loss policy')

    @property
    def key(self):
        return f'uart_{self.framing}_q{self.depth}_drop_{self.overflow}_v1'

    @property
    def sender(self):
        return Path('fixtures/uart_tx',f'reference_{self.framing}.sv').read_text()


TASKS=(Spool(2,'8n1','newest'), Spool(3,'8e1','oldest'))
HEADER="""module spool(input logic clk, rst_n, push, flush, clear_loss,
             input logic [7:0] byte_in, input logic tx_ready,
             output logic tx_valid, output logic [7:0] tx_data,
             output logic loss);"""


def policy(text):
    # Same restricted RTL subset as the existing event tasks. Fixed prefix is
    # explicitly part of this completion exercise, not an HDL equivalence test.
    if not text.startswith(HEADER):
        return 'preserve_interface'
    body=text[len(HEADER):]
    code=re.sub(r'/\*.*?\*/|//[^\n]*',' ',body,flags=re.S)
    if '#' in code or re.search(r'\b(?:spool|uart_tx|monitor|tb)\b',code):
        return 'external_or_delayed'
    return restricted('module accumulator;'+body)


def spec(c):
    loss=('Ignore the new byte and retain every queued byte.' if c.overflow=='newest' else
          'Discard the oldest pending byte and append the new byte.')
    return f"""# Queue bytes for a fixed UART transmitter

Complete queue.sv. Preserve the supplied module header byte for byte. Write only
the body of this module and keep endmodule. Synthesizable SystemVerilog, no
instances, macros, hierarchy, delays, external references or simulator tasks.
The queue holds {c.depth} waiting bytes in order, in addition to the byte on the wire.

Inputs are stable before each rising edge. The fixed {c.framing.upper()} sender samples
tx_data when tx_ready and tx_valid are both high. It serializes LSB first,
16 clocks per bit. It can take another byte on the edge after the stop bit.
Use tx_ready directly. No counters for serial timing are needed in the queue.

* Active-low synchronous reset clears pending data and loss, ignores inputs and
  resets the sender. A reset edge occurs before use.
* Before each non-reset edge, tx_valid must indicate a nonempty queue unless
  flush is high. Present the oldest byte while valid, even during a stall.
  tx_data is unconstrained when invalid. No bypass from a push on an empty queue.
* Flush suppresses transfer, discards every pending byte and ignores any push.
  It never aborts a frame already on the wire.
* Otherwise remove the accepted head first, then append byte_in when push is
  high. A full queue can replace a transferred head without loss on the same edge.
  The producer cannot wait. If no slot is free on a push, report loss.
  {loss}
* loss is registered and sticky. clear_loss clears it on the sampled edge,
  including during flush. A new loss on that edge wins. Flush alone preserves
  the flag. There is no loss event on reset or flush.

Both the queue pins and the actual serial output are checked. Correct the full
design and explicitly submit queue.sv.
"""


def source(c, fault=None, shift=False):
    depth=c.depth
    overwrite=(c.overflow=='oldest') != (fault=='policy')
    out='items[0]' if shift else 'items[head]'
    update='''if (remove) begin
        for (k=1;k<N;k=k+1) items[k-1]<=items[k];
      end
      if (append) items[count-remove]<=byte_in;''' if shift else '''
      if (remove) head <= (head==N-1) ? 0 : head+1;
      if (append) begin
        items[tail]<=byte_in;
        tail <= (tail==N-1) ? 0 : tail+1;
      end'''
    ptr='' if shift else 'head<=0; tail<=0;'
    text=HEADER+f"""
  localparam integer N={depth};
  logic [7:0] items [0:N-1];
  integer head,tail,count,k;
  wire fire=tx_ready && tx_valid;
  wire incoming=push && !flush;
  wire drop=incoming && (count==N) && !fire;
  wire remove=fire{ ' || drop' if overwrite else ''};
  wire append=incoming{ '' if overwrite else ' && !drop'};
  assign tx_valid=!flush && (count!=0);
  assign tx_data={out};
  always_ff @(posedge clk) begin
    if (!rst_n) loss<=0;
    else if (drop) loss<=1;
    else if (clear_loss) loss<=0;
    if (!rst_n || flush) begin
      count<=0; {ptr}
    end else begin
      {update}
      count<=count+append-remove;
    end
  end
endmodule
"""
    transforms={
        'exchange':(' && !fire;', ';'),
        'flush':('assign tx_valid=!flush &&','assign tx_valid='),
        'priority':('if (drop) loss<=1;', 'if (drop && !clear_loss) loss<=1;'),
        'unconditional_pop':('tx_ready && tx_valid;', 'tx_valid;'),
        'discard_flag':('if (clear_loss) loss<=0;', 'if (clear_loss || flush) loss<=0;'),
        'no_cancel':('if (!rst_n || flush)', 'if ((!rst_n && count!==1) || flush)'),
        'head':('assign tx_data=items[head];','assign tx_data=items[tail];')}
    if fault not in (None,'policy'):
        before,after=transforms[fault]
        require(text.count(before)==1,'Ambiguous mutation site')
        text=text.replace(before,after)
    require(not policy(text),'Invalid control source')
    return text


def controls(c):
    yield 'reference',source(c)
    yield 'shift',source(c,shift=True)
    for name in ('policy','exchange','flush','priority','unconditional_pop','discard_flag','no_cancel','head'):
        yield name,source(c,name)


def generate(c,root):
    root.mkdir(exist_ok=False,parents=True)
    initial=HEADER+'\n  // Complete the transmit queue.\nendmodule\n'
    (root/'spec.md').write_text(spec(c))
    (root/'queue.sv').write_text(initial)
    return dict(task_id=c.key,deliverable='queue.sv',spec=fingerprint(spec(c)),
                initial=fingerprint(initial),sender=fingerprint(c.sender))


if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    args=p.parse_args()
    for c in TASKS:
        print(json.dumps(generate(c,args.out/c.key)))
