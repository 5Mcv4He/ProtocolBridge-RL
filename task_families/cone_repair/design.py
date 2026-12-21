"""Combinational ECOs. The FIR cone takes a packed history, with no sampling state."""
from dataclasses import dataclass
from research.phase_ii.audit import require

FIR = 'saturating_fir'
FOLD = 'bitfold-synth-v1'
MODES = dict(edge=(5,-3,2),smooth=(3,2,1),curvature=(3,-6,3),reject=(1,4,-3))
BIT = ('population','trailing_zero','leading_zero','adjacent_changes')
LEGAL = ('direct','alternate')
STARTS = ('design','missing','boundary','order','compound')


@dataclass(frozen=True)
class Cone:
    observer = False
    family: str
    mode: str

    def __post_init__(self):
        require(self.family in (FIR,FOLD) and
                self.mode in (MODES if self.family==FIR else BIT),'Unsupported function')

    @property
    def name(self):
        return f'{self.family}_{self.mode}_eco_v1'

    @property
    def width(self):
        return 12 if self.family==FIR else 8

    @property
    def header(self):
        return f'module target(input logic [{self.width-1}:0] data, output logic [4:0] result);\n'

    def spec(self):
        if self.family==FIR:
            a,b,c = MODES[self.mode]
            task = f"""This is the feed-forward cone of a three-tap filter. Interpret three
packed 4-bit signed two's-complement samples x=data[11:8], y=data[7:4],
z=data[3:0]. Evaluate ({a}*x + ({b})*y + ({c})*z)/4 at full precision,
round ONCE to nearest integer (exact halves to the even neighbor,
including negative halves). Clamp the rounded value to [-8,7].
result[3:0] is this signed 4-bit value, result[4] is 1 precisely when
clamping changed it."""
        else:
            operation = dict(population='Count set bits.',
                             trailing_zero='Count consecutive zeros starting at bit 0. Return 8 on zero.',
                             leading_zero='Count consecutive zeros starting at bit 7. Return 8 on zero.',
                             adjacent_changes='Count adjacent unequal bit pairs, with no wrap from 7 to 0.')
            task = f"""{operation[self.mode]} Put the unsigned count in
result[3:0]. Set result[4] iff the count is zero."""
        return f"""# Functional equivalence / {self.mode}

{task}
Make target.sv equivalent on every binary input. No state or latency.
Use exactly this interface and one ASCII SystemVerilog module up to
24000 bytes. Use continuous assignments or always_comb with blocking
assignments. No initializers on variables, timing controls, primitives,
loops, generates, submodules, functions, tasks, macros or system calls.
Both public and terminal checks enumerate all {1<<self.width} inputs.
{self.header}endmodule
"""

    def source(self,k):
        require(k in STARTS+LEGAL,'Unknown implementation')
        edge,swap,alt = k in ('boundary','compound'),k in ('order','compound'),k=='alternate'
        if k=='design':
            return self.header+'endmodule\n'
        body = arithmetic(self.mode,edge,swap,alt) if self.family==FIR else fold(self.mode,edge,swap,alt)
        if k=='missing':
            body = body.split('  result =')[0]+'  // Complete the encoding.\nend\n'
        return self.header+body+'endmodule\n'


def fold(mode,edge,swap,alt):
    bits = [f'data[{i}]' for i in range(8)]
    if swap:
        bits[0] = bits[1]
    if mode in ('population','adjacent_changes'):
        terms = bits if mode=='population' else [f'({a} ^ {b})' for a,b in zip(bits,bits[1:])]
        compute = ('  n = 0;\n'+''.join(f'  if ({x}) n = n + 1;\n' for x in terms)
                   if alt else '  n = '+' + '.join(terms)+';\n')
    else:
        order = bits if mode=='trailing_zero' else list(reversed(bits))
        if alt:
            compute = '  n = 8;\n'+''.join(f'  if ({order[i]}) n = {i};\n' for i in reversed(range(8)))
        else:
            compute = '  n = '+''.join(f'{x} ? {i} : ' for i,x in enumerate(order))+'8;\n'
    return 'logic [3:0] n;\nalways_comb begin\n'+compute+(
        "  result = {n == "+("1" if edge else "0")+", n};\nend\n")


def arithmetic(mode,edge,swap,alt):
    a,b,c = MODES[mode]
    if swap:
        a,b = b,a
    start = f"""wire signed [3:0] x=data[11:8], y=data[7:4], z=data[3:0];
integer total, q, r, rounded;
always_comb begin
  total = {a}*x + ({b})*y + ({c})*z;
"""
    if alt:
        start += """  q = (total < 0 ? -total : total) / 4;
  r = (total < 0 ? -total : total) % 4;
  if ((r == 3) || (r == 2 && q[0])) q = q + 1;
  rounded = total < 0 ? -q : q;
"""
    else:
        tie = 'r == 2' if edge else 'r == 2 && q[0]'
        start += f"""  q = total >>> 2;
  r = total - 4*q;
  rounded = q + ((r > 2 || ({tie})) ? 1 : 0);
"""
    return start+"""  result = rounded > 7 ? 5'h17 : rounded < -8 ? 5'h18 : {1'b0,rounded[3:0]};
end
"""


def objects():
    for f,modes in ((FIR,MODES),(FOLD,BIT)):
        for mode in modes:
            yield Cone(f,mode)
