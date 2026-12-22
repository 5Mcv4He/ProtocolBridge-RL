"""Two independently specified transaction boundaries on the existing synchronous pin ABI."""
from dataclasses import dataclass
from task_families.transaction_paths.design import Contract, decl, require

LEGAL = ('shift','indexed')
STARTS = ('design','scaffold','shared')
RULES = {'uart': ('vote','center'), 'queue': ('prefix','atomic')}

RX = """Implement the digital receive side of a 4x sampled UART (8N1).
rx is already synchronized. When idle, the first low sample is tick 0
of a start cell. Every cell lasts exactly four ticks numbered 0..3.
Decide its bit at tick 3, using the rule below. A high start decision
cancels the frame. Otherwise follow with eight data cells LSB first,
then a stop cell. Ignore new starts throughout these cells. At tick 3
of stop only, pulse valid and output the byte if stop decides high,
or pulse framing if low. All three outputs are zero otherwise, including
byte_out on error. After cancellation or stop, resume idle search at
the very next tick, even if the line remains low."""

FIFO = """A three-entry FIFO stores two-bit event IDs. Each cycle first
remove one old head iff pop and nonempty. removed indicates that removal
and value gives the removed ID or zero when none. Then consider new
offers offer[0] carrying a and offer[1] carrying b in that order. Append
accepted offers, even on full exchange. There is no bypass on empty.
accepted is the mask actually appended. Discard all rejected offers.
Free space for the rule below includes the slot freed by this pop."""

CHANGE = dict(vote='Use majority of ticks 1,2,3 in every cell.',
              center='Use tick 2 alone in every cell.',
              prefix='Admit as many offers as fit, preferring lane 0.',
              atomic='If all offers fit admit them all, else admit none.')


@dataclass(frozen=True)
class Device(Contract):
    def __post_init__(self):
        require(self.mode in RULES[self.family],'Unspecified mode')

    @property
    def name(self):
        return f"capture_{self.mode}_{'monitor' if self.observer else 'device'}_v1"

    @property
    def inputs(self):
        if self.family=='uart':
            return [(1,'rst'),(1,'rx')]
        return [(1,'rst'),(2,'offer'),(2,'a'),(2,'b'),(1,'pop')]

    @property
    def outputs(self):
        if self.family=='uart':
            return [(1,'valid'),(1,'framing'),(8,'byte_out')]
        return [(2,'accepted'),(1,'removed'),(2,'value')]

    def spec(self):
        job = ('Implement a pin checker. Drive bad exactly on a mismatch of any got_* '
               'with the required outputs, including on reset. Even consecutive observations '
               'may be corrupted. Never use observations to update the reference state.'
               if self.observer else 'Implement the device.')
        return f"""{job}
{RX if self.family=='uart' else FIFO}
{CHANGE[self.mode]}
Sample inputs and outputs immediately BEFORE each positive edge.
All inputs are binary and unrestricted after the initial reset.
Synchronous rst overrides all rules, clears storage and returns to idle.
Every device output is zero in the reset cycle itself.
Deliver target.sv with the following exact interface. One synthesizable
ASCII SystemVerilog module up to 24000 bytes, no loops, tasks, functions,
hierarchy, initialization, macros, generate, delays or system calls.
{self.header}endmodule
"""

    def source(self,k):
        require(k in STARTS+LEGAL+('opposite',),'Invalid starter')
        if k=='design':
            return self.header+'endmodule\n'
        if k=='opposite':
            return peer(self).source('shift')
        code = self.header
        if self.observer:
            code += ''.join(decl('',w,n).strip()+';\n' for w,n in self.outputs)
        body = receive(self.mode,k) if self.family=='uart' else insert(self.mode,k)
        code += body
        if self.observer and k!='scaffold':
            code += 'assign bad = '+' || '.join(f'(got_{n} != {n})' for _,n in self.outputs)+';\n'
        return code+'endmodule\n'


def peer(c):
    return Device(c.family,next(m for m in RULES[c.family] if m!=c.mode),c.observer)


def objects():
    for family,modes in RULES.items():
        for mode in modes:
            for obs in (False,True):
                yield Device(family,mode,obs)


def receive(mode,k):
    head = """logic [5:0] tick;
logic [7:0] data;
logic early,mid;
"""
    if k=='scaffold':
        return head
    write = 'data <= {sampled,data[7:1]};'
    capture = 'tick == 39'
    sample = "(early & mid) | (mid & rx) | (rx & early)" if mode=='vote' else 'mid'
    if k=='indexed':
        write = "data[tick[5:2]-1] <= sampled;"
        capture = 'tick[5:2] == 9 && &tick[1:0]'
        if mode=='vote':
            sample = "({1'b0,early}+mid+rx) >= 2"
    elif k=='shared':
        sample = 'rx'
    return head+f"""wire sampled = {sample};
wire done = !rst && {capture};
assign valid = done && sampled;
assign framing = done && !sampled;
assign byte_out = valid ? data : 0;
always @(posedge clk) begin
  if (rst) begin tick<=0; data<=0; early<=0; mid<=0; end
  else begin
    if (tick[1:0]==1) early<=rx;
    if (tick[1:0]==2) mid<=rx;
    if (tick==0) tick<=rx ? 0 : 1;
    else if ((tick==3 && sampled) || done) tick<=0;
    else tick<=tick+1;
    if (tick>=7 && tick<=35 && tick[1:0]==3) {write}
  end
end
"""


def insert(mode,k):
    head = """logic [1:0] used;
logic [5:0] entries;
"""
    if k=='scaffold':
        return head
    choose = '1' if mode=='prefix' else "!(offer==3 && left==2)"
    if k=='shared':
        choose = "!(offer==3 && left!=0)"
    base = head+f"""assign removed = !rst && pop && used!=0;
wire [1:0] left = used-removed;
assign accepted[0] = !rst && offer[0] && left<3 && {choose};
assign accepted[1] = !rst && offer[1] && (left+offer[0]<3) && {choose};
wire [1:0] first = accepted[0] ? a : b;
always @(posedge clk)
  if (rst) used<=0;
  else used<=left+accepted[0]+accepted[1];
"""
    if k=='indexed':
        return base+"""logic [1:0] rd,wr;
wire [1:0] nxt = wr==2 ? 0 : wr+1;
assign value = removed ? entries[rd*2+:2] : 0;
always @(posedge clk) begin
  if (rst) begin rd<=0; wr<=0; entries<=0; end
  else begin
    if (removed) rd<=rd==2 ? 0 : rd+1;
    if (accepted!=0) begin
      entries[wr*2+:2]<=first;
      wr<=nxt;
      if (accepted==3) begin
        entries[nxt*2+:2]<=b;
        wr<=nxt==2 ? 0 : nxt+1;
      end
    end
  end
end
"""
    return base+"""assign value = removed ? entries[1:0] : 0;
wire [5:0] old = removed ? entries>>2 : entries;
always @(posedge clk) begin
  if (rst) entries<=0;
  else if (accepted==3) entries<=left==0 ? {2'b0,b,a} : {b,a,old[1:0]};
  else if (accepted!=0) entries<=left==0 ? {4'b0,first} :
                       left==1 ? {2'b0,first,old[1:0]} : {first,old[3:0]};
  else entries<=old;
end
"""
