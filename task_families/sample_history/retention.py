"""A tiny always-on checkpoint and a volatile configuration register."""
FAMILY = 'checkpoint_island'
RULES = {
    'before': 'When checkpoint and write coincide, save the old volatile value.',
    'after': 'When checkpoint and write coincide, save the incoming value.',
}
INPUTS = [(1,'rst'), (1,'power'), (1,'write_en'), (1,'save_en'), (2,'cfg')]
OUTPUTS = [(1,'clamp'), (1,'reload'), (2,'pins')]
TEXT = """The always-on checkpoint and volatile configuration start at zero.
Outside reset, loss of power immediately clamps pins to zero and clears
only the volatile state. A return to power requires two consecutive powered
cycles. Both are clamped. Pulse reload in the second and install the saved
value at its edge. A drop restarts this sequence, including after reset.
After those two cycles, while powered, clamp and reload are low. Drive pins
from the volatile register before the edge. At each such edge write_en
writes cfg and save_en checkpoints the volatile value. Keep each register
if its enable is low. Ignore both commands whenever clamped or in reset.
Only reset can clear the checkpoint without a save. Reset itself forces
clamp, reload and pins to zero."""

RESET = (1,0,0,0,0)
IDLE = (0,1,0,0,0)
DROP = (0,0,1,1,3)
PROBES = (IDLE,IDLE,(0,1,1,0,1),(0,1,0,1,0),DROP,IDLE,IDLE,IDLE,
          (0,1,1,1,2),DROP,IDLE,DROP,IDLE,IDLE,IDLE)


def step(mode, state, row):
    rst, power, write, save, cfg = row
    if rst:
        return None, (0,0,0)
    saved, remaining, live = state or (0,2,0)
    if not power:
        return (None if not saved else (saved,2,0)), (1,0,0)
    if remaining:
        return (saved,remaining-1,saved if remaining==1 else 0), (1,int(remaining==1),0)
    next_live = cfg if write else live
    if save:
        saved = live if mode=='before' else next_live
    return (saved,0,next_live), (0,0,live)


def rtl(mode, kind):
    decl = """logic [1:0] stored, active_cfg;
logic [1:0] startup;
"""
    if kind=='scaffold':
        return decl
    alt = kind in ('alternate','rewrite')
    saved = 'active_cfg' if mode=='before' else '(write_en ? cfg : active_cfg)'
    if kind in ('shared', 'rewrite', 'compound'):
        saved = "cfg" if not alt else "{cfg[1],cfg[0]}"
    powered = '' if kind in ('state','compound') else '!power || '
    count = "startup <= {startup[0],1'b1};" if alt else 'if (startup < 2) startup <= startup+1;'
    ready = 'startup[1]' if alt else '(startup == 2)'
    return decl+f"""assign clamp = !rst && ({powered}!{ready});
assign reload = !rst && power && (startup == 1);
assign pins = (rst || clamp) ? 0 : active_cfg;
always_ff @(posedge clk) begin
  if (rst || !power) begin
    startup <= 0;
    active_cfg <= 0;
    if (rst) stored <= 0;
  end else begin
    {count}
    if (reload) active_cfg <= stored;
    if ({ready}) begin
      if (write_en) active_cfg <= cfg;
      if (save_en) stored <= {saved};
    end
  end
end
"""
