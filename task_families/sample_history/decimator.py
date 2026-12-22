"""Signed two-tap decimation with explicit tie policy and saturation."""
from fractions import Fraction

FAMILY = 'paired_decimator'
RULES = {
    'even': 'For an exact half, choose the even integer.',
    'away': 'For an exact half, round away from zero.',
}
INPUTS = [(1,'rst'), (1,'valid'), (4,'code')]
OUTPUTS = [(1,'emit'), (4,'result'), (1,'clipped')]
TEXT = """Filter non-overlapping pairs of valid signed four-bit two's complement
samples. Ignore gaps without losing the pending sample. At each second
valid input emit exactly one result in that cycle, then begin a new pair.
Compute (5*first - 3*second)/4 at full precision. Round to the nearest
integer by the rule below, then saturate to [-8, 7] in four-bit two's
complement. Raise clipped iff saturation changed the rounded value.
Drive all outputs zero except on emission."""

RESET = (1,0,0)
PROBES = ((0,1,0),(0,1,1),(0,1,2),(0,1,0),(0,1,8),(0,0,7),(0,1,7),(0,1,6),(0,1,0))


def step(mode, state, row):
    rst, valid, code = row
    if rst or not valid:
        return None if rst else state, (0,0,0)
    x = code if code<8 else code-16
    if state is None:
        return x, (0,0,0)
    ideal = Fraction(5*state-3*x, 4)
    rounded = round(ideal)
    if mode=='away' and ideal.denominator==2:
        rounded = int(ideal + (Fraction(1,2) if ideal>0 else Fraction(-1,2)))
    result = max(-8, min(7, rounded))
    return None, (1,result%16,int(rounded!=result))


def rtl(mode, kind):
    decl = """logic pending;
logic signed [3:0] saved;
logic signed [3:0] sample_now;
integer acc, rounded;
"""
    if kind=='scaffold':
        return decl
    alt = kind in ('alternate','rewrite')
    lost = kind in ('state','compound')
    if kind in ('shared','rewrite','compound'):
        action = 'rounded = acc / 4;' if not alt else 'rounded = (acc < 0) ? -((-acc) >> 2) : (acc >> 2);'
    elif alt:
        # Split at the mathematical floor, with a nonnegative remainder.
        tie = 'rounded[0]' if mode=='even' else '(acc > 0)'
        action = f"""rounded = acc >>> 2;
  if (acc[1:0] == 3 || (acc[1:0] == 2 && {tie})) rounded = rounded+1;"""
    else:
        tie = 'rounded[0]' if mode=='even' else "1'b1"
        action = f"""rounded = (acc < 0 ? -acc : acc) / 4;
  if ((acc < 0 ? -acc : acc) % 4 == 3 || (acc[1:0] == 2 && {tie})) rounded = rounded+1;
  if (acc < 0) rounded = -rounded;"""
    idle = 'else pending <= 0;' if lost else ''
    return decl+f"""assign sample_now = code;
assign emit = !rst && pending && valid;
always_ff @(posedge clk) begin
  if (rst) begin pending <= 0; saved <= 0; end
  else if (valid) begin
    pending <= !pending;
    if (!pending) saved <= sample_now;
  end {idle}
end
always_comb begin
  acc = 5*saved - 3*sample_now;
  {action}
  clipped = emit && (rounded > 7 || rounded < -8);
  result = !emit ? 0 : rounded > 7 ? 7 : rounded < -8 ? 8 : rounded[3:0];
end
"""
