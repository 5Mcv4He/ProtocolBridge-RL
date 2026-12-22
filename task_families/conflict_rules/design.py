"""Paired one-edge control design. Only the contract decides the conflict policy."""
from dataclasses import dataclass
from functools import cached_property
from task_families.pulse_controls import design as d

# One differing sentence. Never expose generator identifiers or fault names to a solver.
RULES = {
    'fifo': (('rst','full','push','pop','flush'), ('take','full_d'),
             'One-place FIFO. Flush overrides both requests and empties the queue. '
             'Pop consumes only old data. take accepts a push into an available place. '
             'full_d is next occupancy. ',
             ('A full place stays unavailable to a push until the next edge even on a pop.',
              'Popping a full place makes it available to a push on this edge.')),
    'status': (('rst','pending','event_in','w1c','mask'), ('irq','pending_d'),
               'Sticky hardware status. event_in sets pending. Software write-one-clear w1c clears it. '
               'Otherwise retain pending. pending_d is next pending. irq reports pending_d unless masked. '
               'Mask suppresses reporting only. ',
               ('Clear wins simultaneous set and clear.', 'Set wins simultaneous set and clear.')),
    'lease': (('rst','owned','request','release_in','match','block'), ('grant','owned_d'),
              'Single DMA lease. Release frees an old lease only on tag match. block inhibits grants only. '
              'Grant an unblocked request when free. A grant acquires the lease. owned_d is next ownership. ',
              ('Availability for grants is sampled before release.',
               'Availability for grants is sampled after release.')),
    'divider': (('rst','phase','tick','pause','sync'), ('carry','phase_d'),
                'Two-phase prescaler. Each tick while not paused toggles phase. '
                'carry pulses for a 1 to 0 toggle, never for a clear. phase_d is next phase. '
                'Sync clears phase even while paused. ',
                ('Sync suppresses a simultaneous tick.', 'Process a simultaneous tick after sync clear.'))
}

# Two repairs of identical erroneous behavior, two shared mechanisms per interface.
# These formulas are independent of the conflict rule.
SHARED = {
    'fifo': (('push','full | push'), ('push & ~pop','full & ~pop')),
    'status': (('pending','event_in'), ('event_in & ~mask','pending & ~w1c')),
    'lease': (('request','owned | request'), ('~owned & request','owned & ~release_in')),
    'divider': (('phase & tick','phase ^ tick'), ('tick & ~pause','phase & ~sync'))
}
ARMS = ('local','shared','rewrite','coupled','complete','blank','polarity','priority')
CONTROLS = ('good','alternate')+tuple(x for x in ARMS if x not in ('complete','blank'))


@dataclass(frozen=True)
class Cell:
    family: str
    policy: bool

    @property
    def name(self):
        return f'conflict_{self.family}_{int(self.policy)}_v1'

    @property
    def inputs(self):
        return RULES[self.family][0]

    @property
    def outputs(self):
        return RULES[self.family][1]

    @cached_property
    def space(self):
        return d.space(self)

    def spec(self):
        _,_,base,detail = RULES[self.family]
        return d.description(self,base+detail[self.policy])

    def expected(self,b):
        if b[0]:
            return 0,0
        if self.family=='fifo':
            _,full,push,pop,flush = b
            if flush:
                return 0,0
            queue = ['old'] if full else []
            room = not queue
            if pop and queue:
                queue.pop()
            if push and (room or (self.policy and not queue)):
                queue.append('new')
            return int('new' in queue),len(queue)
        if self.family=='status':
            _,state,event,clear,mask = b
            actions = [(event,1),(clear,0)]
            for applies,new in reversed(actions) if self.policy else actions:
                if applies:
                    state = new
            return int(state and not mask),state
        if self.family=='lease':
            _,owner,req,release,match,block = b
            available = not owner
            if release and match:
                owner = 0
            if self.policy:
                available = not owner
            if available and req and not block:
                return 1,1
            return 0,owner
        _,count,tick,pause,sync = b
        if sync:
            count = 0
            if not self.policy:
                return 0,0
        count += int(tick and not pause)
        return divmod(count,2)

    def logic(self,policy):
        if self.family=='fifo':
            accept = 'push & (~full | pop)' if policy else 'push & ~full'
            return f'~flush & ({accept})',f'~flush & ((full & ~pop) | ({accept}))'
        if self.family=='status':
            state = 'event_in | (pending & ~w1c)' if policy else '~w1c & (pending | event_in)'
            return f'~mask & ({state})',state
        if self.family=='lease':
            keep = 'owned & ~(match & release_in)'
            free = '~owned | (match & release_in)' if policy else '~owned'
            grant = f'request & ~block & ({free})'
            return grant,f'({keep}) | ({grant})'
        carry = '~sync & phase & tick & ~pause'
        state = '(phase & ~sync) ^ (tick & ~pause)' if policy else '~sync & (phase ^ (tick & ~pause))'
        return carry,state

    def alternate(self):
        if self.family=='fifo':
            reject = 'full & ~pop' if self.policy else 'full'
            fill = 'push' if self.policy else '(push & ~full)'
            return f'~(flush | ~push | ({reject}))',f'((~pop & full) | {fill}) & ~flush'
        if self.family=='status':
            quiet = '(~pending | w1c) & ~event_in' if self.policy else 'w1c | (~event_in & ~pending)'
            return f'~(mask | ({quiet}))',f'~({quiet})'
        if self.family=='lease':
            busy = '(~release_in | ~match) & owned'
            deny = f'block | ~request | ({busy if self.policy else "owned"})'
            return f'~({deny})',f'~({deny}) | ({busy})'
        high = 'phase & ~sync'
        step = 'tick & ~pause' if self.policy else 'tick & ~pause & ~sync'
        return f'({step}) & ({high})',f'(({high}) | ({step})) & ~(({high}) & ({step}))'

    def source(self,arm):
        d.require(arm in ARMS+('good','alternate'),'Unknown starter')
        if arm=='blank':
            return ''
        a,b = self.logic(self.policy ^ (arm=='priority'))
        if arm=='alternate':
            a,b = self.alternate()
        if arm=='local':
            # Drop the next-state update without touching the pulse path.
            b = self.inputs[1]
        if arm=='polarity':
            a = f'~({a})'
        if arm in ('shared','rewrite','coupled'):
            a,b = SHARED[self.family][int(arm=='coupled')]
        def gate(expr):
            if arm in ('rewrite','alternate'):
                return f'~(rst | ~({expr}))'
            return f'~rst & ({expr})'
        out = [f'assign {k} = {gate(expr)};\n' for k,expr in zip(self.outputs,(a,b),strict=True)]
        if arm=='complete':
            return out[0]
        return ''.join(reversed(out) if arm in ('rewrite','alternate') else out)


def cells():
    for name in RULES:
        for policy in (False,True):
            yield Cell(name,policy)
