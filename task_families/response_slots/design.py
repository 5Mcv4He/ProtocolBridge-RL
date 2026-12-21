"""One ordered bridge, one independent-tag return path. Local synchronous pin profiles."""
from dataclasses import dataclass
from itertools import product
from research.phase_ii.audit import require
from task_families.transaction_paths.design import Contract,decl

READ = 'axil_to_apb4_queue_003'
BURST = 'burst_audit'
STARTS = ('design','scaffold','capacity','identity','compound')
LEGAL = ('positive','negative')


def modes(family):
    require(family in (READ,BURST),'Unsupported endpoint')
    policy = ('zero','forward') if family==READ else ('abort','drain')
    return ['_'.join(a) for a in product(('elastic','registered'),policy)]


@dataclass(frozen=True)
class Endpoint(Contract):
    def __post_init__(self):
        require(self.mode in modes(self.family),'Unsupported timing')

    @property
    def inputs(self):
        if self.family==READ:
            return [(1,'rst'),(1,'arvalid'),(8,'araddr'),(1,'pready'),(8,'prdata'),
                    (1,'pslverr'),(1,'rready')]
        return [(1,'rst'),(1,'req'),(1,'tag'),(1,'two'),(8,'base'),
                (1,'beat'),(1,'rid'),(1,'err')]

    @property
    def outputs(self):
        if self.family==READ:
            return [(1,'arready'),(1,'psel'),(1,'penable'),(8,'paddr'),
                    (1,'rvalid'),(8,'rdata'),(1,'rerr')]
        return [(1,'ready'),(1,'orphan'),(1,'last'),(8,'address'),(2,'owned')]

    def spec(self):
        timing,error = self.mode.split('_')
        bypass = timing=='elastic'
        if self.family==READ:
            ready = 'or a response retires now' if bypass else 'at the start of this sample'
            payload = 'return zero' if error=='zero' else 'still return prdata'
            body = f"""Build a read-only AXI-Lite to APB local profile, FIFO order, two slots.
Ownership starts on arvalid && arready and ends ONLY on rvalid && rready.
arready iff a slot is free {ready}. Address is the full byte araddr.
A request accepted on an empty queue enters APB SETUP on the NEXT sample.
Always serve the oldest. SETUP (psel=1,penable=0) lasts one sample, then
ACCESS (both high) until pready. Hold paddr in both. Ignore pready outside
ACCESS. On completion latch pslverr as rerr and prdata as rdata (on error,
{payload}). Starting on the sample AFTER completion assert rvalid
and hold the response until it retires. Do NOT issue any APB while rvalid.
If there is another request, including a simultaneous arrival, enter its
SETUP immediately on the sample after retirement. Otherwise idle. paddr=0
outside SETUP and ACCESS. rdata=rerr=0 unless rvalid."""
        else:
            ready = 'or it completes now' if bypass else 'before this sample'
            abort = 'An err beat terminates immediately.' if error=='abort' else 'err never shortens the burst.'
            body = f"""Maintain a pair of independently scheduled read bursts, tags 0 and 1.
A req && ready allocates tag, starting at base with two beats if two=1,
otherwise one. ready depends on tag even if req=0, and is high iff
that tag is free {ready}. owned is pre-edge allocation, bit i for tag i.
Each beat=1 returns one beat to rid, in any interleaving. Check the OLD
allocation even if req is high. orphan iff an unallocated tag receives a
beat. Ignore such a beat. For a valid return present its address, the
current byte address of that tag, and assert last iff terminating this burst.
Otherwise last and address are zero. {abort} A nonfinal beat advances
only that tag by four bytes modulo 256. On its final beat release the tag.
If also accepting a request, allocate AFTER return processing."""
        goal = ('Write a scoreboard. Assert bad iff any got_* disagrees this sample, '
                'including reset. Advance predicted state from inputs alone.' if self.observer
                else 'Implement the endpoint.')
        return f"""# {self.family} / {self.mode}
{goal}
{body}
All input combinations are defined. Compare pins just before every rising
edge. Commit state at the edge. Initially rst=1. Synchronous active high
rst overrides all, immediately zeroing all predicted endpoint outputs and
clearing allocation and transaction state at the edge.
Deliver target.sv, one synthesizable ASCII SystemVerilog module up to
24000 bytes with this ordered interface. No initial values, loops,
hierarchy, tasks, functions, delays, generates, macros or system calls.
{self.header}endmodule
"""

    def source(self,kind):
        require(kind in STARTS+LEGAL,'Unknown starting artifact')
        if kind=='design':
            return self.header+'endmodule\n'
        text = self.header
        if self.observer:
            text += ''.join(decl('',w,n).strip()+';\n' for w,n in self.outputs)
        render = bridge if self.family==READ else bursts
        text += render(*self.mode.split('_'),kind=='negative',kind in ('capacity','compound'),
                       kind in ('identity','compound'),kind=='scaffold')
        if self.observer:
            text += 'assign bad = '+' || '.join(f'(got_{n} != {n})' for w,n in self.outputs)+';\n'
        return text+'endmodule\n'


def bridge(timing,error,invert,early,live,partial):
    offset = 2 if invert else 0
    step = '-' if invert else '+'
    count = '2 - level' if invert else 'level'
    room = ' || retire' if timing=='elastic' else ''
    if early:
        room += ' || rvalid'
    address = 'araddr' if live else 'head'
    data = 'pslverr ? 0 : prdata' if error=='zero' else 'prdata'
    body = f"""logic [1:0] level;
wire [1:0] count = {count};
logic [7:0] head, tail, result_q;
logic waiting, reply, failed;
assign psel = !rst && count != 0 && !reply;
assign penable = psel && waiting;
assign paddr = psel ? {address} : 0;
assign rvalid = !rst && reply;
assign rdata = rvalid ? result_q : 0;
assign rerr = rvalid && failed;
wire retire = rvalid && rready;
assign arready = !rst && (count < 2{room});
wire push = arready && arvalid;
"""
    if partial:
        return body+'// Complete the state transitions.\n'
    return body+f"""always @(posedge clk) begin
  if (rst) begin level <= {offset}; waiting <= 0; reply <= 0; end
  else begin
    level <= level {step} push {'+' if invert else '-'} retire;
    if (retire && count==2) head <= tail;
    if (push) begin
      if (count==0 || (retire && count==1)) head <= araddr;
      else tail <= araddr;
    end
    if (psel && !waiting) waiting <= 1;
    if (penable && pready) begin
      waiting <= 0; reply <= 1;
      result_q <= {data}; failed <= pslverr;
    end
    if (retire) reply <= 0;
  end
end
"""


def bursts(timing,error,invert,early,live,partial):
    index = 'tag' if live else 'rid'
    bypass = ' || (last && tag==rid)' if timing=='elastic' else ''
    if early:
        bypass += ' || (valid && tag==rid)'
    abort = ' || err' if error=='abort' else ''
    body = f"""logic [1:0] busy, more;
logic [7:0] a0, a1;
assign owned = rst ? 0 : {'~' if invert else ''}busy;
wire valid = beat && owned[rid];
assign orphan = !rst && beat && !owned[rid];
assign last = valid && (!more[rid]{abort});
assign address = valid ? ({index} ? a1 : a0) : 0;
assign ready = !rst && (!owned[tag]{bypass});
"""
    if partial:
        return body+'// Complete the state transitions.\n'
    body += f"""always @(posedge clk) begin
  if (rst) begin busy <= {3 if invert else 0}; a0 <= 0; a1 <= 0; end
  else begin
    if (valid) begin
      if (last) busy[rid] <= {int(invert)};
      more[rid] <= 0;
      if (rid) a1 <= a1+4; else a0 <= a0+4;
    end
    if (req && ready) begin
      busy[tag] <= {int(not invert)};
      more[tag] <= two;
      if (tag) a1 <= base; else a0 <= base;
    end
  end
end
"""
    return body


def objects():
    for family in (READ,BURST):
        for mode in modes(family):
            for observer in (False,True):
                yield Endpoint(family,mode,observer)
