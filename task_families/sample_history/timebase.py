"""Recover event time from a narrow, occasionally discontinuous counter."""

FAMILY = 'epoch_reconstruction'
RULES = {
    'discard': 'On a discontinuity ignore the sample and keep the previous timestamp.',
    'resync': 'On a discontinuity immediately install the raw nibble as a new timestamp with zero high bits.',
}
INPUTS = [(1,'rst'), (1,'valid'), (4,'tick')]
OUTPUTS = [(1,'event_ok'), (1,'missed'), (6,'stamp')]
TEXT = """Reconstruct a six-bit timestamp from four-bit sampled timer readings.
Only valid samples participate. Ignore all other tick values. After reset
there is no previous timestamp. The first valid sample is accepted as
an unsigned timestamp with zero high bits. For each later valid sample
find the forward distance from the low four bits of the previous timestamp
to tick, modulo 16. Distances 0 through 5 are accepted, including repeats.
Advance the timestamp by that distance modulo 64. A distance above 5
indicates a discontinuity. Pulse event_ok on accepted samples only, missed
on discontinuities only. Drive stamp with the resulting timestamp in the
same cycle, including a discontinuity. Hold stamp in gaps, zero if unset."""

RESET = (1,0,0)
PROBES = ((0,1,4),(0,1,9),(0,1,14),(0,1,2),(0,0,12),(0,1,7),(0,1,13),(0,1,8))


def step(mode, state, row):
    rst, valid, tick = row
    if rst:
        return None, (0,0,0)
    # First possible matching tick on the unwrapped timeline.
    event = missed = 0
    if valid:
        start = state or 0
        candidate = next(t for t in range(start, start+16) if t%16==tick)
        if state is None or candidate-start<=5:
            state = candidate%64
            event = 1
        else:
            missed = 1
            if mode=='resync':
                state = tick
    return state, (event, missed, state or 0)


def rtl(mode, kind):
    decl = """logic seen;
logic [5:0] prior;
logic [3:0] delta;
"""
    if kind=='scaffold':
        return decl
    # Equivalent defective controllers use different representations of the carry.
    other = kind in ('alternate','rewrite')
    broken = kind in ('shared','rewrite','compound')
    keep = 'seen' if kind not in ('state','compound') else "1'b0"
    accept = "1'b1" if broken else ("!seen || delta < 6" if other else "!seen || delta <= 5")
    reject = "{2'b00,tick}" if mode=='resync' and not broken else 'prior'
    update = ("{prior[5:4] + {1'b0,(tick < prior[3:0])},tick}" if other
              else "prior + {2'b00,delta}")
    return decl+f"""assign delta = tick - prior[3:0];
assign event_ok = !rst && valid && ({accept});
assign missed = !rst && valid && !event_ok;
assign stamp = rst ? 6'd0 : (!valid ? prior : (missed ? {reject} :
               (!seen ? {{2'b00,tick}} : ({update}))));
always_ff @(posedge clk) begin
  prior <= stamp;
  if (rst) seen <= 0;
  else if (valid) seen <= 1;
  else seen <= {keep};
end
"""
