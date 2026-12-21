"""Transfer the transaction task machinery to timers and filtered interrupt capture."""
from dataclasses import dataclass
from itertools import product

from research.phase_ii.audit import require
from task_families.transaction_paths.design import Contract,decl

WATCH = 'window_watchdog'
CAPTURE = 'qualified_edge'
LEGAL = ('binary','unary')
STARTS = ('design','scaffold','threshold','acknowledge','compound')


def objects():
    for f,policies in [(WATCH,('restart','trip')),(CAPTURE,('rise','both'))]:
        for mode,priority,obs in product(policies,('set','clear'),(False,True)):
            yield Supervisor(f,mode+'_'+priority,obs)


@dataclass(frozen=True)
class Supervisor(Contract):
    def __post_init__(self):
        mode,priority = self.mode.split('_')
        require(priority in ('set','clear') and mode in {WATCH:('restart','trip'),
                CAPTURE:('rise','both')}[self.family],'Unknown event policy')

    @property
    def inputs(self):
        ending = 'feed' if self.family==WATCH else 'pin'
        return [(1,k) for k in ('rst','enable','tick',ending,'ack','mask')]

    @property
    def outputs(self):
        return [(1,k) for k in ('state_bit','event_now','pending','irq')]

    def spec(self):
        mode,priority = self.mode.split('_')
        if self.family==WATCH:
            last = ('A feed at age 4 is legal and restarts without an event.' if mode=='restart'
                    else 'A feed at age 4 is too late and triggers an event.')
            behavior = f"""Age starts at 0. state_bit is 1 at ages 2 through 4 inclusive.
Each tick with no feed advances age by one except at 4, where the
timer expires, pulses event_now and restarts at age 0. Every feed
on a tick restarts at 0. Feeding at ages 0 or 1 pulses event_now.
Feeding at ages 2 and 3 causes no event. {last}
Ignore feed without tick."""
        else:
            qual = ('rising transitions only' if mode=='rise' else 'both rising and falling transitions')
            behavior = f"""A previously synchronized pin is sampled only on ticks.
state_bit is its accepted level, initially zero. It changes at the
edge of the third consecutive tick sampling the opposite level.
A tick at the accepted level cancels partial progress. Gaps between
ticks retain progress. On that third tick pulse event_now for {qual}.
Accept both kinds of changes regardless of event selection."""
        role = ('Predict independently. Assert bad exactly when at least one got_* pin differs '
                'from its prediction, including reset. Never take state from got_*.' if self.observer
                else 'Implement the event supervisor.')
        return f"""# {self.family} / {self.mode}
{role}
{behavior}

Use the supplied module interface. All binary input combinations are
defined. Observe outputs immediately BEFORE each rising edge including
the first. Update state at the edge. Synchronous rst (high initially)
or enable=0 dominates everything, forces all predicted device outputs
to zero immediately and clears all state at the edge.

Otherwise state_bit and pending show stored values before this tick.
Without tick there is no event. pending is a sticky event flag,
initially zero. event_now sets it at the edge and ack clears it even
without tick. On simultaneous event_now and ack, {priority} wins.
irq is pending AND NOT mask. Masking has no effect on storage or
event_now. Do not gate irq with ack.

Use plain RTL inside target only. No initial blocks, macros, hierarchy,
system tasks, delays, loops, functions, generate blocks or other modules.
"""


    def source(self,k):
        require(k in LEGAL+STARTS,'Unknown start')
        text = self.header
        if k=='design':
            return text+'endmodule\n'
        if self.observer:
            text += ''.join(decl('',w,n).strip()+';\n' for w,n in self.outputs)
        text += 'wire clear_state = rst || !enable;\n'
        mode,priority = self.mode.split('_')
        f = watch if self.family==WATCH else capture
        text += f(mode,k=='unary',k in ('threshold','compound'),k=='scaffold')
        text += latch((priority=='set')!=(k in ('acknowledge','compound')),k=='unary')
        if self.observer:
            text += 'assign bad = '+' || '.join(f'(got_{n} != {n})' for w,n in self.outputs)+';\n'
        return text+'endmodule\n'


def latch(setting,unary):
    if unary:
        a,b = ('event_now','ack') if setting else ('ack','event_now')
        body = f"""if ({a}) sticky <= 1'b{int(setting)};
  else if ({b}) sticky <= 1'b{int(not setting)};"""
    else:
        eq = 'event_now || (sticky && !ack)' if setting else '(event_now || sticky) && !ack'
        body = 'sticky <= '+eq+';'
    return f"""logic sticky;
assign pending = !clear_state && sticky;
assign irq = pending && !mask;
always @(posedge clk)
  if (clear_state) sticky <= 0;
  else {body}
"""


def watch(mode,unary,fault,empty):
    if unary:
        body = """logic [4:0] age;
wire late = age[4];
assign state_bit = !clear_state && (|age[4:2]);
always @(posedge clk)
  if (clear_state || (tick && (late || feed))) age <= 1;
  else if (tick) age <= age << 1;
"""
    else:
        body = """logic [2:0] age;
wire late = (age == 4);
assign state_bit = !clear_state && age >= 2;
always @(posedge clk)
  if (clear_state) age <= 0;
  else if (tick) age <= (feed || late) ? 0 : age + 1;
"""
    if empty:
        return body+'// TODO detect events\n'
    early = 'age == 0' if fault else '!state_bit'
    timeout = 'late' if mode=='trip' else 'late && !feed'
    return body+f'assign event_now = !clear_state && tick && ((feed && {early}) || ({timeout}));\n'


def capture(mode,unary,fault,empty):
    if unary:
        counter = """logic [1:0] history;
wire confirmed = &history;
always @(posedge clk)
  if (clear_state || (tick && (pin == level || confirmed))) history <= 0;
  else if (tick) history <= {history[0],1'b1};
"""
    else:
        counter = """logic [1:0] count;
wire confirmed = count == THRESHOLD;
always @(posedge clk)
  if (clear_state) count <= 0;
  else if (tick) count <= (pin == level || confirmed) ? 0 : count + 1;
""".replace('THRESHOLD','1' if fault else '2')
    body = 'logic level;\n'+counter+"""wire change = tick && pin != level && confirmed;
assign state_bit = !clear_state && level;
always @(posedge clk)
  if (clear_state) level <= 0;
  else if (change) level <= pin;
"""
    if empty:
        return body+'// TODO detect events\n'
    return body+'assign event_now = !clear_state && change'+(' && pin' if mode=='rise' else '')+';\n'
