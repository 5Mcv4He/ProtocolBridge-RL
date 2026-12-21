"""Framed receivers with gaps. A serial sample and a raster have different commit rules."""
from dataclasses import dataclass
from itertools import product
from research.phase_ii.audit import require
from task_families.transaction_paths.design import Contract,decl

AUDIO = 'stereo_mailbox'
VIDEO = 'display_monitor'
LEGAL = ('forward','reverse')
STARTS = ('design','scaffold','gap','boundary','compound')


@dataclass(frozen=True)
class Receiver(Contract):
    def __post_init__(self):
        require(self.mode in profiles(self.family),'Unknown format')

    @property
    def inputs(self):
        common = [(1,'rst'),(1,'valid')]
        if self.family==AUDIO:
            return common+[(1,k) for k in ('ws','sd','take','clear')]
        return common+[(1,'sof'),(1,'eol'),(8,'pixel')]

    @property
    def outputs(self):
        if self.family==AUDIO:
            return [(1,'full'),(1,'lost'),(16,'pair'),(1,'publish')]
        return [(1,'active'),(1,'bad_line'),(1,'complete'),(8,'value')]

    def spec(self):
        a,b,c = self.mode.split('_')
        if self.family==AUDIO:
            slot = ('ws marks the current channel.' if a=='direct' else
                    'Use ws from the preceding VALID bit. For the first valid bit after reset assume previous ws=0.')
            collision = ('overwrite the old pair' if b=='replace' else 'retain the old pair and drop the new one')
            conflict = 'clear wins' if c=='clear' else 'loss wins'
            body = f"""Receive a continuous stereo data stream, one sd bit per valid sample.
{slot} Channel 0 is left. A change of channel restarts assembly at the
current bit, discarding a partial byte. Collect groups of eight valid bits
MSB first. A pause preserves all assembly state including ws history.
A complete left byte replaces any unpaired left byte. Ignore a completed
right byte without a left. A complete right byte with a saved left forms
a 16-bit pair (left in the high byte), consuming the saved left regardless
of mailbox capacity. Partial words never replace the saved left.
full and pair show the pre-edge mailbox. Show zero when empty. take reads
and removes the old pair, even if valid is low. Accept a completed pair if
the mailbox was empty or was read on that edge. On a collision with an
unread full mailbox, {collision}. Drive publish high combinationally exactly
when writing a new pair. An unread collision sets sticky lost even when
overwriting. clear clears lost. On simultaneous loss and clear, {conflict}.
lost shows the pre-edge flag."""
        else:
            policy = ('Start a new frame even if currently active, discarding the old one.'
                      if a=='restart' else 'Ignore sof while active and count the pixel normally.')
            reduction = ('sum modulo 256' if b=='sum' else 'bitwise XOR')
            recovery = ('cancel the entire frame' if c=='cancel' else
                        'discard the current line and retry that line from its first pixel on the next valid sample')
            body = f"""Receive three lines of five pixels per frame. Sample pixel, sof and eol
only when valid. Blanking pauses all state. active shows the pre-edge frame
state. Start only with a valid sof pixel, which counts as pixel one.
{policy} eol must coincide exactly with pixel five of every line.
On any early eol or missing eol at pixel five, pulse bad_line immediately,
{recovery}. Ignore valid non-sof samples if inactive.
Compute the {reduction} of all fifteen accepted pixels. Only on the
last pixel of a correct final line assert complete, present the reduction
including that pixel on value and end the frame. Otherwise value=0.
A rejected line contributes no pixels to the reduction."""
        job = ('Implement a scoreboard driving bad exactly on mismatches between any observed '
               'got_* and predicted output in the current cycle. Predict using only true '
               'inputs, including across corrupted observations. Check reset too.' if self.observer
               else 'Implement the complete receiver.')
        return f"""# {self.family} / {self.mode}

{job}
{body}

Every sample and comparison occurs just BEFORE the rising edge. The edge
commits state changes. First cycle rst=1. Synchronous active-high rst
overrides everything, immediately drives every device output low and
clears all history at the edge. Every input tuple is possible.
Deliver one synthesizable SystemVerilog module in target.sv with the
following ordered ANSI interface, ASCII up to 24000 bytes. No initialization,
loops, hierarchy, tasks, functions, delays, generates, macros, typedefs,
system calls or additional files.
{self.header}endmodule
"""

    def source(self,k):
        require(k in STARTS+LEGAL,'Unknown source')
        if k=='design':
            return self.header+'endmodule\n'
        body = self.header
        if self.observer:
            body += ''.join(decl('',n,x).strip()+';\n' for n,x in self.outputs)
        render = audio if self.family==AUDIO else video
        body += render(*self.mode.split('_'),k=='reverse',k in ('gap','compound'),
                       k in ('boundary','compound'),k=='scaffold')
        if self.observer:
            body += 'assign bad = '+' || '.join(f'(got_{n} != {n})' for w,n in self.outputs)+';\n'
        return body+'endmodule\n'


def audio(a,b,c,reverse,gap,boundary,scaffold):
    channel = 'ws' if a=='direct' else 'previous'
    overflow = "1'b1" if b=='replace' else "(!occupied || take)"
    sticky = '(flag || collision) && !clear' if c=='clear' else '(flag && !clear) || collision'
    count = '7 - remaining' if reverse else 'remaining'
    inc = 'remaining - 1' if reverse else 'remaining + 1'
    start,one = (7,6) if reverse else (0,1)
    text = f"""logic [2:0] remaining, bits_seen;
logic [7:0] left, assembled;
logic [15:0] mailbox_q;
logic channel, previous, owner, complete_byte, have_left, collision, occupied, flag;
assign bits_seen = {count};
assign channel = {channel};
assign complete_byte = valid && owner == channel && bits_seen == {6 if boundary else 7};
assign full = !rst && occupied;
assign pair = full ? mailbox_q : 0;
assign lost = !rst && flag;
assign collision = complete_byte && channel && have_left && occupied && !take;
always @(posedge clk) begin
    if (rst) begin remaining <= {start}; previous <= 0; owner <= 0; assembled <= 0; end
    else if ({"1'b1" if gap else "valid"}) begin
        previous <= ws;
        owner <= channel;
        remaining <= (channel != owner) ? {one} : {inc};
        assembled <= {{assembled[6:0],sd}};
    end
end
"""
    if scaffold:
        return text+'// Implement channel pairing, mailbox and sticky loss.\n'
    return text+f"""assign publish = !rst && complete_byte && channel && have_left && {overflow};
always @(posedge clk) begin
    if (rst) begin have_left <= 0; occupied <= 0; flag <= 0; end
    else begin
        flag <= {sticky};
        if (complete_byte) begin
            have_left <= !channel;
            if (!channel) left <= {{assembled[6:0],sd}};
        end
        if (publish) begin
            mailbox_q <= {{left,assembled[6:0],sd}};
            occupied <= 1;
        end else if (take) occupied <= 0;
    end
end
"""


def video(a,b,c,reverse,gap,boundary,scaffold):
    op = '+' if b=='sum' else '^'
    valid = "1'b1" if gap else 'valid'
    start = '!running' if a=='ignore' else "1'b1"
    x = '4 - column' if reverse else 'column'
    empty,one = (4,3) if reverse else (0,1)
    inc = 'column - 1' if reverse else 'column + 1'
    retry = "1'b1" if c=='retry' else "1'b0"
    body = f"""logic [2:0] column, pos;
logic [1:0] line_q;
logic [7:0] total, partial;
logic running, fresh, sample;
assign active = !rst && running;
assign fresh = sof && {start};
assign sample = !rst && {valid} && (running || sof);
assign pos = fresh ? 0 : {x};
assign bad_line = sample && (eol != (pos == {3 if boundary else 4}));
assign complete = sample && eol && !bad_line && !fresh && line_q == 2;
assign value = complete ? (total {op} partial {op} pixel) : 0;
"""
    if scaffold:
        return body+'// Implement frame tracking and reduction.\n'
    return body+f"""always @(posedge clk) begin
    if (rst) begin
        running <= 0; line_q <= 0; column <= {empty}; total <= 0; partial <= 0;
    end else if (sample) begin
        if (fresh) begin total <= 0; line_q <= 0; end
        if (bad_line) begin running <= {retry}; column <= {empty}; partial <= 0; end
        else if (eol) begin
            total <= total {op} partial {op} pixel;
            line_q <= line_q + 1;
            partial <= 0; column <= {empty}; running <= !complete;
        end else begin
            partial <= fresh ? pixel : partial {op} pixel;
            column <= fresh ? {one} : {inc};
            running <= 1;
        end
    end
end
"""


def profiles(family):
    if family==AUDIO:
        axes = [('direct','delayed'),('drop','replace'),('clear','loss')]
    else:
        require(family==VIDEO,'Unknown family')
        axes = [('restart','ignore'),('sum','xor'),('cancel','retry')]
    return ['_'.join(x) for x in product(*axes)]


def objects():
    for family in (AUDIO,VIDEO):
        for mode in profiles(family):
            for observer in (False,True):
                yield Receiver(family,mode,observer)
