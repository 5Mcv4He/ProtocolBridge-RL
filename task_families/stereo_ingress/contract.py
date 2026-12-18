"""Two slot alignments, three retention policies, two status priorities."""
from dataclasses import dataclass
from itertools import product

from research.phase_ii.audit import require
from research.phase_iv import audio_wire

INPUTS = 'rst first_bit last_bit ws prev_ws select_right saved_right live full take protect pending clear'.split()
OUTPUTS = 'next_right write_word next_pending'.split()
LEGAL = ('reference','alternative')
FAULTS = ('boundary','resample','retention','clear_order','combined')


@dataclass(frozen=True)
class Port:
    lag: int
    retention: str
    clear_wins: bool

    def __post_init__(self):
        require(self.retention in ('drop','replace','guard') and self.lag in (0,1)
                and type(self.clear_wins) is bool,'Unknown profile')

    @property
    def name(self):
        return f"stereo_{self.lag}_{self.retention}_{'clear' if self.clear_wins else 'loss'}"

    @property
    def source(self):
        return 'shift_tx' if self.lag else 'left'

    def spec(self):
        alignment = ('WS changes at the last bit of the old slot. A new WS level announces the NEXT slot.'
                     if self.lag else 'WS identifies the current slot through its last bit.')
        action = dict(drop='keep the unread word and discard the new one',
                      replace='overwrite the unread word with the new one',
                      guard='keep the unread word when protect is high, otherwise overwrite it')[self.retention]
        tie = 'clear takes priority' if self.clear_wins else 'loss takes priority'
        return f"""Repair policy.sv, the single-bit controls for an audio capture port.

An upstream framer supplies alternating right (WS=1) and left (WS=0) slots of
eight serial bits, MSB first. At each rising edge first_bit and last_bit
mark bit 1 and bit 8 of this slot. prev_ws is ws sampled one cycle ago.
{alignment}

The fixed shell shifts data and updates state at every edge. All inputs below are
the values just BEFORE that edge. Implement these three outputs on every edge:
* next_right drives the saved_right register. Sample select_right on first_bit,
  hold saved_right otherwise. Software may change select_right at any time.
* write_word pulses only to store a complete word of the selected channel on
  last_bit. Compare that slot's channel with saved_right. live means a first bit
  has been seen since reset. Ignore partial words. The single mailbox is full
  when full=1. take consumes an old full word before arrival on that edge,
  leaving room even when initially full. A take when empty does nothing.
  On a selected complete arrival with NO room, {action}.
  protect is relevant only if specified in that rule.
* next_pending drives a sticky loss flag. Keep pending until clear. Each selected
  complete arrival without room loses one word (including an overwrite) and sets
  this flag. If loss and clear coincide, {tie}.
Synchronous active-high rst overrides everything, making all three outputs zero.
It also empties the mailbox and cancels the partial word. Framing continues.

The controls are also checked in isolation. Treat every input as independent
except that first_bit and last_bit cannot both be true. Determine channel by
ws for zero delay, prev_ws for one-bit delay, even under injected state.
This port has {self.lag} bit(s) of delay.
Use exactly one assign per output. Inputs: {' '.join(INPUTS)}.
Outputs: {' '.join(OUTPUTS)}. All are single bits. Only input names, 1'b0,
1'b1, parentheses, unary ~ and binary &, ^ and | are allowed. No XNOR token,
adjacent ~~ or comments. No output references. Max 160 tokens, 2048 ASCII bytes.
Submit the three assignments without a module wrapper.
"""


def ports():
    bank = audio_wire.json.loads((audio_wire.ROOT/'audio.json').read_text())
    audio_wire.review(bank)
    for p in product((0,1),('drop','replace','guard'),(False,True)):
        c = Port(*p)
        require(bank[c.source]['offsets'][0]==c.lag and bank[c.source]['width']==8,
                'Unsupported lane')
        yield c


def program(c,mode):
    require(mode in LEGAL+FAULTS,'Unexpected flaw')
    channel = 'prev_ws' if c.lag else 'ws'
    if mode in ('boundary','combined'):
        channel = 'ws' if c.lag else '~ws'
    target = 'select_right' if mode=='resample' else 'saved_right'
    sample = f'(live & last_bit & ~({channel} ^ {target}))'
    room = '(~full | take)'
    retention = c.retention
    if mode in ('retention','combined'):
        retention = {'drop':'replace','replace':'guard','guard':'drop'}[retention]
    permit = {'drop':room,'replace':"1'b1",'guard':f'({room} | ~protect)'}[retention]
    loss = f'({sample} & full & ~take)'
    first = '(first_bit & select_right) | (~first_bit & saved_right)'
    if mode=='alternative':
        first = '(~first_bit | select_right) & (first_bit | saved_right)'
        permit = f'~(~({permit}))'
    flag = (f'(~clear & (pending | {loss}))' if c.clear_wins ^ (mode=='clear_order')
            else f'((pending & ~clear) | {loss})')
    return ''.join(f'assign {name} = ~rst & ({expr});\n' for name,expr in
                   zip(OUTPUTS,(first,sample+' & '+permit,flag),strict=True))
