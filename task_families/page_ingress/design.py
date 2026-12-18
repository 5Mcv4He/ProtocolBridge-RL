"""Parameter discovery, streamed CRC and atomic firmware handoff."""
from dataclasses import dataclass
from itertools import product
import json

from research.phase_iv import flash_wire
from research.phase_ii.audit import require


HEADER = """module discovery(
 input wire clk,rst,abort,valid,first,ack,
 input wire [7:0] din, input wire [15:0] crc_next,
 output wire [15:0] crc_in,
 output reg busy,done, output reg [1:0] bad,
 output reg pending, output reg [31:0] geometry
);"""
LEGAL = ('linear','parallel')
FAULTS = ('seed','tail','header','isolation','commit','dual')


@dataclass(frozen=True)
class Profile:
    latest: bool
    restart: bool
    invalidate: bool

    @property
    def name(self):
        return 'param_%s_%s_%s'%('last' if self.latest else 'first',
                                  'restart' if self.restart else 'drop',
                                  'discard' if self.invalidate else 'retain')

    def spec(self,label):
        job = 'Implement' if label=='design' else 'Repair'
        abort = ('allow a simultaneous valid first byte to start a new page' if self.restart
                 else 'discard even a simultaneous valid first byte')
        accept = ('always publish, overwriting an older pending value' if self.latest else
                  'publish only if no value is pending after this edge’s ack')
        reject = ('clear pending and zero geometry' if self.invalidate else
                  'leave the mailbox as it stands after ack')
        return f"""{job} a synthesizable discovery-page receiver for a flash controller.

{HEADER}

The asynchronous bus has already been sampled. All inputs are binary. All
outputs except crc_in are registered on the rising edge and checked after
that same edge. Synchronous active high reset clears everything, including
the mailbox. The following rules apply otherwise.

A page is 256 bytes indexed 0..255. Accept byte 0 on valid && first, even
if this cancels a partial page. With valid=0 ignore first and din. A valid
non-first byte is accepted only if collecting. abort cancels the partial
page and discards continuations on that edge. On abort, {abort}.
Pauses do not advance the index. busy after an edge means collecting a
partial page (including after byte 0). No reports on discarded input.

The first four bytes must be ASCII ONFI (4F 4E 46 49). Bytes 80..83 form
a 32-bit little-endian geometry value. All other body fields are opaque.
An external combinational engine, already supplied, calculates crc_next
from crc_in and din, MSB first, left shift, polynomial 16'h8005.
Drive crc_in for each accepted body byte 0..253 combinationally BEFORE
that edge: 16'h4F4E at byte 0 and the saved previous crc_next afterwards.
The engine follows din even in idle cycles. Save its result only as needed.
crc_in at other times is don't care. Append the raw CRC for bytes 0..253,
low byte at 254 and high at 255. No complement or final reflection.

On accepting byte 255 pulse done for that cycle, setting bad[1] for a
signature mismatch and bad[0] for CRC mismatch independently. Otherwise
drive done and bad to zero. Malformed pages also complete on byte 255.

The firmware mailbox is separate. ack clears pending and zeros geometry
on every edge with ack=1, including pauses and abort. Apply ack FIRST.
On a good completion, {accept}. Publishing sets pending and stores the
entire assembled geometry. On a bad completion, {reject}. In all other
cases preserve the mailbox after ack. Partial data must never leak to it.

Submit one ANSI module in the given port order. Use reg, wire or logic,
continuous assignments and always, always_ff or always_comb with if or case
and fixed storage. No loops, generate, typedefs, attributes, hierarchy,
submodules, directives, tasks, functions, escaped names, delays, system
calls, assertions or initialization. Maximum 24000 ASCII bytes.
"""

    def program(self,k):
        require(k in LEGAL+FAULTS+('design',),'Unsupported start')
        if k=='design':
            return HEADER+'\nendmodule\n'
        seed = "16'h4e4f" if k=='seed' else "16'h4f4e"
        tail = '{lo,din}' if k in ('tail','dual') else '{din,lo}'
        verify = "1'b0" if k=='header' else 'wrong'
        update = self.latest ^ (k in ('commit','dual'))
        publish = "1'b1" if update else '(!pending || ack)'
        first = 'valid && first'+('' if self.restart else ' && !abort')
        clear = 'pending<=0; geometry<=0;' if self.invalidate else ''
        leak = 'geometry<=stage;' if k=='isolation' else ''
        check = f'{tail}!=sum' if k!='parallel' else '|(sum^{din,lo})'
        store = 'stage<={din,stage[31:8]};' if k!='parallel' else (
            "case(idx) 80:stage[7:0]<=din; 81:stage[15:8]<=din; "
            "82:stage[23:16]<=din; 83:stage[31:24]<=din; endcase")
        return HEADER+f"""
 reg [7:0] idx,lo;
 reg [15:0] sum;
 reg [31:0] stage;
 reg wrong;
 wire begin_page = {first};
 wire mismatch = {check};
 assign crc_in = begin_page ? {seed} : sum;
 always @(posedge clk) begin
  if (rst) begin
   busy<=0; done<=0; bad<=0; pending<=0; geometry<=0;
   idx<=0; lo<=0; sum<=0; stage<=0; wrong<=0;
  end else begin
   done<=0; bad<=0;
   if(ack) begin pending<=0; geometry<=0; end
   if(begin_page) begin
    busy<=1; idx<=1; stage<=0; wrong<=din!=8'h4f; sum<=crc_next;
   end else if(abort) begin
    busy<=0;
   end else if(valid && busy) begin
    idx<=idx+1'b1;
    if(idx<=253) sum<=crc_next;
    case(idx)
     1: if(din!=8'h4e) wrong<=1;
     2: if(din!=8'h46) wrong<=1;
     3: if(din!=8'h49) wrong<=1;
     254: lo<=din;
     255: begin
      busy<=0; done<=1; bad<={{{verify},mismatch}};
      if({verify} || mismatch) begin {clear} end
      else if({publish}) begin pending<=1; geometry<=stage; end
     end
    endcase
    if(idx>=80 && idx<=83) begin {store} {leak} end
   end
  end
 end
endmodule
"""


def targets():
    flash_wire.audit(json.loads((flash_wire.ROOT/'flash.json').read_text()))
    for triple in product((False,True),repeat=3):
        yield Profile(*triple)
