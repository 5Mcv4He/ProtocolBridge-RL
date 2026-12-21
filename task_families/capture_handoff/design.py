"""Commit a sampled tag or a validated page, never an intermediate result."""
from dataclasses import dataclass
from itertools import product
from task_families.transaction_paths.design import Contract,decl
from research.phase_ii.audit import require

LINE = 'sampled_receiver'
PAGE = 'page_ingress'
LEGAL = ('primary','alternate')
STARTS = ('design','scaffold','capture','retire','compound')


def modes(family):
    require(family in (LINE,PAGE),'No such producer')
    profiles = ('one','two') if family==LINE else ('restart','ignore')
    return ['_'.join(x) for x in product(profiles,('keep','overwrite'))]


@dataclass(frozen=True)
class Handoff(Contract):
    def __post_init__(self):
        require(self.mode in modes(self.family),'Unknown handoff')

    @property
    def inputs(self):
        common = [(1,'rst'),(1,'cancel'),(1,'ack')]
        if self.family==LINE:
            return common+[(1,'start'),(1,'launch'),(2,'path'),(1,'heavy'),(1,'late'),(7,'tag')]
        return common+[(1,'valid'),(1,'first'),(8,'din')]

    @property
    def outputs(self):
        return [(1,'busy'),(1,'done'),(1,'bad_frame'),(1,'full'),(8,'payload'),(1,'lost')]

    def spec(self):
        mode,policy = self.mode.split('_')
        if self.family==LINE:
            n = 1 if mode=='one' else 2
            body = f"""A fixed-aperture comparator receives a single pulse. Accept start
when not busy. Capture all parameters including tag on acceptance.
On the accepted edge plus {n} clock(s) assert done and offer
{{tag, comparator_bit}}. busy is high on every intervening sample and
on the done sample. Ignore any start while busy. bad_frame is always 0.
Each measurement begins discharged. launch=0 gives zero. For launch=1
the calibrated comparator bit is below. path selects line resistance.
heavy=0/1 selects 1/2 pF and late=0/1 selects 2/3 ns.
             (heavy,late)   00   01   10   11
path 0 (660 ohm)             1    1    1    1
path 1 (1300 ohm)            1    1    0    1
path 2 (1850 ohm)            0    1    0    0
path 3 disconnected          0    0    0    0"""
        else:
            rule = ('discard the old partial page and restart with this byte'
                    if mode=='restart' else 'treat first as low and consume normally')
            body = f"""Receive one compact calibration page at a time. A valid first byte
starts a page. While busy, if another valid first arrives, {rule}.
Ignore non-first bytes when idle. valid=0 pauses regardless of first.
A page contains five bytes: marker 0xA7, sequence, gain, bias, checksum.
On the fifth valid byte assert done, end the page, and assert bad_frame
iff marker is wrong or the XOR of all five bytes is nonzero. Continue
through the fifth byte even for a bad marker. Only a good page offers
a result, gain+bias modulo 256. busy shows a partial page before the edge."""
        overflow = ('drop the new offer' if policy=='keep' else 'replace the old payload')
        job = ('Write a checker driving bad iff any got_* differs from its expected value. '
               'Use only inputs to predict future values. Include reset.' if self.observer
               else 'Implement this receiver and the handoff.')
        return f"""# {self.family} / {self.mode}
{job}
{body}

Every input combination is defined. Check pins immediately before the
rising edge. State commits on that edge. Synchronous rst (high on first
sample) overrides all, forces all predicted device outputs to zero and
clears state. Otherwise cancel suppresses done, bad_frame and new starts,
discarding the conversion or partial page at the edge. It does not hide
pre-edge busy or affect mailbox operations.
full and payload show the pre-edge mailbox (payload zero if empty).
ack consumes any old result, including during cancel. If a result is
offered, store it after consumption. If still full then {overflow}.
Pulse lost on an offer to a still full mailbox, even when overwriting.
No output pulses except as specified. Deliver target.sv, one synthesizable
SystemVerilog module using exactly these ordered ports, ASCII up to 24000
bytes. No initialization, loops, hierarchy, tasks, functions, delays,
generates, macros or system calls.
{self.header}endmodule
"""

    def source(self,k):
        require(k in STARTS+LEGAL,'Unknown source')
        if k=='design':
            return self.header+'endmodule\n'
        text = self.header
        if self.observer:
            text += ''.join(decl('',w,n).strip()+';\n' for w,n in self.outputs)
        mode,policy = self.mode.split('_')
        render = line if self.family==LINE else page
        text += 'wire [7:0] offer;\n'+render(mode,k=='alternate',k in ('capture','compound'))
        text += mailbox(policy,k=='alternate',k in ('retire','compound'),k=='scaffold')
        if self.observer:
            text += 'assign bad = '+' || '.join(f'(got_{n} != {n})' for w,n in self.outputs)+';\n'
        return text+'endmodule\n'


def mailbox(policy,inverse,fault,scaffold):
    ready = '1' if policy=='overwrite' else '!lost'
    return f"""logic occupied;
logic [7:0] saved;
assign full = !rst && {'!' if inverse else ''}occupied;
assign payload = full ? saved : 0;
wire put = done && !bad_frame;
assign lost = put && full{'' if fault else ' && !ack'};
""" + ('// Complete mailbox state transitions.\n' if scaffold else f"""always @(posedge clk) begin
  if (rst) occupied <= {int(inverse)};
  else if (put && ({ready})) begin saved <= offer; occupied <= {int(not inverse)}; end
  else if (ack) occupied <= {int(inverse)};
end
""")


def line(mode,reverse,fault):
    n = 1 if mode=='one' else 2
    logic = ('path==0 || (path==1 && (!heavy || late)) || (path==2 && late && !heavy)'
             if not reverse else 'path==3 ? 0 : path==2 ? !heavy && late : path==1 ? late || !heavy : 1')
    return f"""logic [1:0] left;
logic [7:0] captured;
wire bit_in = launch && ({logic});
assign busy = !rst && left!=0;
assign done = !rst && !cancel && left==1;
assign bad_frame = 0;
assign offer = {'{tag,bit_in}' if fault else 'captured'};
always @(posedge clk) begin
  if (rst || cancel) left <= 0;
  else if (busy) left <= left - 1;
  else if (start) begin left <= {n}; captured <= {{tag,bit_in}}; end
end
"""


def page(mode,reverse,fault):
    return f"""logic [2:0] pos;
logic [7:0] check_q, total;
logic header_bad;
assign busy = !rst && pos!=0;
wire begin_page = valid && first && {'!busy' if mode=='ignore' else "1'b1"};
assign done = busy && !cancel && valid && pos==4 && !begin_page;
assign bad_frame = done && (header_bad || (check_q!=din));
assign offer = total;
always @(posedge clk) begin
  if (rst || cancel) pos <= 0;
  else if (begin_page) begin
    pos <= 1; check_q <= {'0' if fault else 'din'}; header_bad <= din!=167; total <= 0;
  end else if (valid && busy) begin
    check_q <= check_q ^ din;
    if (pos==2 || pos==3) total <= {'din + total' if reverse else 'total + din'};
    pos <= done ? 0 : pos+1;
  end
end
"""


def objects():
    for f in (LINE,PAGE):
        for m in modes(f):
            for observer in (False,True):
                yield Handoff(f,m,observer)
