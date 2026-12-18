"""Combinational decisions at a LIN peripheral's synchronous service boundary."""
from dataclasses import dataclass
from itertools import product

from research.phase_ii.audit import require

# A profile fixes the public contract, not a test list.
PROFILES = {
    'mailbox': ('valid drain complete selected good sticky clear',
                'remove store alarm_next',
                """A one-slot receive mailbox holds an old byte when valid. A drain
request removes that byte if present, even if an unrelated or bad frame ends.
An arrival is a completed, selected frame with good validation. Store an
arrival in any available slot. Raise sticky overflow on a lost arrival.
alarm_next is the new sticky level. Normally clear discards old sticky,
but a fresh overflow wins over clear.""",
                ('Drain frees the slot on this same edge.',
                 'Storage cannot be reused on its drain edge. A full slot loses the arrival even on drain.')),
    'reply': ('valid busy header selected finish good cancel',
              'reserve consume busy_next',
              """A publisher may reserve a snapshot of a valid buffered byte at a
selected header. Only the existing busy snapshot can finish. consume
retires it exactly on good finish. A failed finish releases the reservation
but keeps the byte. cancel releases any lock without consumption and
suppresses a new reservation. reserve is the pulse to lock a snapshot.
busy_next is the new lock level. valid describes the available snapshot
source, independent of the old lock. A finish while idle is ignored.""",
              ('A busy lock prevents any new reservation on this edge.',
               'A failed finish permits immediate re-reservation. A good finish cannot reuse the consumed byte.')),
    'notify': ('pending ack masked complete selected good full',
               'capture pending_next irq_next',
               """A completed selected frame raises an event if the checksum is bad
or storage is full. Raise pending on every event, even when masked.
Acknowledgment ack clears the old pending bit, but a new event wins.
irq_next is pending_next gated by the inverse of masked. capture controls
a one-byte diagnostic latch recording a new event.""",
               ('Keep the first event until ack. On ack the latch accepts a new event immediately.',
                'Record the most recent event even when a prior event is still pending.'))
}


@dataclass(frozen=True)
class Contract:
    kind: str
    variant: int

    def __post_init__(self):
        require(self.kind in PROFILES and type(self.variant) is int and self.variant in (0,1),
                'Unknown service policy')

    @property
    def name(self):
        return f'lin_{self.kind}_{self.variant}_v1'

    @property
    def inputs(self):
        return ['reset']+PROFILES[self.kind][0].split()

    @property
    def outputs(self):
        return PROFILES[self.kind][1].split()

    def rows(self):
        return product((0,1),repeat=len(self.inputs))

    def spec(self):
        _,_,rule,variants = PROFILES[self.kind]
        return f"""# LIN peripheral service logic

Repair policy.sv, a fragment inserted inside a fixed controller. The
serial front end has already decoded the header and payload. Every name
is a single bit. Values are sampled just before one clock edge. Produce
the pulses for that edge and the indicated next state. Treat all input
combinations as specified, even if unusual on the physical bus.
reset is active high and forces all three outputs to zero.

Inputs in order: {' '.join(self.inputs)}
Outputs in order: {' '.join(self.outputs)}

{rule}
{variants[self.variant]}

Deliver exactly one continuous assignment per output, in any order.
Use assign name = expression; with only the listed inputs, 1'b0, 1'b1,
bitwise ~ & ^ | and parentheses. Group nested negations with parentheses. Do not read outputs, use comments,
logical operators, declarations, or a module wrapper. Maximum 2048 ASCII
bytes, 160 tokens. Every identifier, constant, punctuation and operator
counts once. Read both files, edit the fragment, test and explicitly submit.
"""

    def expected(self,bits):
        reset,*rest = bits
        if reset:
            return (0,0,0)
        if self.kind=='mailbox':
            valid,drain,end,hit,ok,old,clear = rest
            remove = valid and drain
            occupied = valid and (self.variant or not drain)
            store = lost = 0
            if end and hit and ok:
                if occupied:
                    lost = 1
                else:
                    store = 1
            return remove,store,int(lost or (old and not clear))
        if self.kind=='reply':
            valid,busy,header,hit,end,ok,cancel = rest
            if cancel:
                return (0,0,0)
            if busy:
                if not end:
                    return (0,0,1)
                if ok:
                    return (0,1,0)
                if not self.variant:
                    return (0,0,0)
            lock = valid and header and hit
            return lock,0,lock
        pending,ack,masked,end,hit,ok,full = rest
        retain = pending and not ack
        fault = end and hit and (not ok or full)
        new = int(retain or fault)
        capture = int(fault and (self.variant or not retain))
        return capture,new,int(new and not masked)


def family():
    for variant in (0,1):
        for kind in PROFILES:
            yield Contract(kind,variant)
