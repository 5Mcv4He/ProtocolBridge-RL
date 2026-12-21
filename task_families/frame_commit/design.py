"""Commit only validated transactions on two different decoded peripheral interfaces."""
from dataclasses import dataclass
from itertools import product
from task_families.transaction_paths.design import Contract,decl
from research.phase_ii.audit import require

SPMI,LIN = 'spmi','lin_service'
STARTS = ('design','scaffold','integrity','collision','compound')
LEGAL = ('primary','alternate')


def objects():
    for family,variants in [(SPMI,('little','swap')),(LIN,('classic','enhanced'))]:
        for a,b,obs in product(variants,('drain','defer'),(False,True)):
            yield Frame(family,a+'_'+b,obs)


@dataclass(frozen=True)
class Frame(Contract):
    def __post_init__(self):
        a,b = self.mode.split('_')
        require(self.family in (SPMI,LIN) and b in ('drain','defer') and
                a in (('little','swap') if self.family==SPMI else ('classic','enhanced')),
                'Unknown service profile')

    @property
    def inputs(self):
        fields = [(1,'rst'),(1,'abort_frame'),(1,'take'),(1,'start'),(8,'octet'),(1,'valid')]
        return fields+([(1,'parity')] if self.family==SPMI else [])

    @property
    def outputs(self):
        return [(1,'busy'),(1,'commit'),(1,'fault'),(1,'drop_word'),(1,'full'),(16,'word_out')]

    def spec(self):
        rule,reuse = self.mode.split('_')
        if self.family==SPMI:
            part = f"""SPMI extended write service. start is an already decoded header
for our peripheral. octet then supplies the register address. Accept ONLY
address 0x2A. Other starts abort the old frame and return to idle.
Two later valid payload bytes X,Y follow. Each payload byte with parity
must have odd parity. Ignore parity on headers. Check both bytes but
report errors only on Y. A valid pair offers the concatenation
{'{Y,X}' if rule=='little' else '{X,Y}'}, high byte first."""
        else:
            part = f"""LIN two-byte receive service. start is a decoded header boundary
and octet is the protected identifier. Require low six ID bits 0x12,
bit 6 = ID0 XOR ID1 XOR ID2 XOR ID4 and bit 7 = NOT(ID1 XOR ID3 XOR
ID4 XOR ID5). Ignore all other headers, discarding any partial frame.
Receive three subsequent valid bytes X,Y,C. Offer {{Y,X}}, high byte
first, only if C is the ones complement of the byte sum of
{'X,Y' if rule=='classic' else 'the protected identifier,X,Y'}.
Use end-around carry (subtract 255 whenever a sum exceeds 255).
Report checksum errors only on C."""
        rule = ('take frees space for a simultaneous arrival' if reuse=='drain' else
                'a pre-edge full slot blocks a simultaneous arrival even on take')
        job = ('Set bad iff any got_* value differs from your prediction, including reset. '
               'Never update state from observed outputs.' if self.observer else 'Implement this endpoint.')
        return f"""# {self.family} / {self.mode}
{job}
{part}

There is no wire encoding or bus arbitration to implement. All input
patterns are defined. Outputs are checked immediately BEFORE the rising
edge, state updates at the edge. Synchronous rst on the first cycle and
whenever high forces all predicted device outputs to zero and clears state.
Otherwise busy indicates a partial frame, full a stored word and word_out
its value or zero if empty, all before the edge. take consumes a stored
word independently of frame handling. abort_frame discards partial state
and ignores the input byte. Otherwise start has priority, even over valid
and during a frame. A start does not need valid. Absent both, valid=0
pauses and valid=1 consumes octet only while busy.
On the final valid byte end the frame. Assert exactly one pulse then:
fault for an invalid payload, otherwise commit if there is room, else
drop_word. For this profile, {rule}. Only commit writes a word, after
any consumption. All pulses are zero otherwise.
Deliver target.sv, one synthesizable SystemVerilog module with the exact
ordered ports below, ASCII up to 24000 bytes. No initialization, loops,
hierarchy, tasks, functions, delays, generates, macros or system calls.
{self.header}endmodule
"""

    def source(self,k):
        require(k in STARTS+LEGAL,'Unknown start')
        text = self.header
        if k=='design':
            return text+'endmodule\n'
        if self.observer:
            text += ''.join(decl('',w,n).strip()+';\n' for w,n in self.outputs)
        rule,reuse = self.mode.split('_')
        text += decoder(rule,k=='alternate',k in ('integrity','compound'))
        text += slot(reuse,k=='alternate',k in ('collision','compound'),k=='scaffold')
        if self.observer:
            text += 'assign bad = '+' || '.join(f'(got_{n} != {n})' for w,n in self.outputs)+';\n'
        return text+'endmodule\n'


def decoder(rule,reverse,broken):
    bus = rule in ('little','swap')
    last = 2 if bus else 3
    first,final = (last,1) if reverse else (1,last)
    if bus:
        setup = """wire selected = octet == 8'h2a;
wire parity_ok = ^{octet,parity};
logic first_ok;
"""
        update = 'first_ok <= parity_ok;'
        check = 'parity_ok' if broken else 'first_ok && parity_ok'
        payload = '{octet,x}' if rule=='little' else '{x,octet}'
    else:
        setup = """wire selected = octet == 8'h92;
logic [7:0] y;
wire [9:0] total = {2'b0,x} + {2'b0,y} + """+("10'd146" if rule=='enhanced' else "10'd0")+""";
wire [7:0] reduced = total>510 ? total-510 : total>255 ? total-255 : total;
"""
        update = ''
        check = 'octet == ~reduced' if not broken else 'octet == ~total[7:0]'
        payload = '{y,x}'
    return "logic [7:0] x;\n"+setup+f"""logic [1:0] phase;
wire [15:0] value = {payload};
assign busy = !rst && phase!=0;
wire step = busy && !abort_frame && !start && valid;
wire finish = step && phase=={final};
assign fault = finish && !({check});
always @(posedge clk) begin
  if(rst || abort_frame) phase <= 0;
  else if(start) phase <= selected ? {first} : 0;
  else if(step) begin
    if(phase=={first}) begin x <= octet; {update} end
    {'' if bus else 'if(phase==2) y <= octet;'}
    phase <= finish ? 0 : phase {'-' if reverse else '+'} 1;
  end
end
"""


def slot(reuse,inverted,broken,scaffold):
    free = (reuse=='drain')!=broken
    return f"""logic flag;
logic [15:0] saved;
assign full = !rst && {'!' if inverted else ''}flag;
assign word_out = full ? saved : 0;
""" + ('// Implement fault-free publication and consuming reads.\n' if scaffold else f"""assign drop_word = finish && !fault && full{' && !take' if free else ''};
assign commit = finish && !fault && !drop_word;
always @(posedge clk) begin
  if(rst) flag <= {int(inverted)};
  else if(commit) begin saved <= value; flag <= {int(not inverted)}; end
  else if(take) flag <= {int(inverted)};
end
""")
