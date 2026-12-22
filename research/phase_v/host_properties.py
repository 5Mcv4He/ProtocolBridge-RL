"""Small response obligations derived from the SWD host study, with matched incorrect drafts."""
from dataclasses import dataclass
from itertools import product

from research.phase_ii.audit import fingerprint,require
from task_families.event_properties import verify as engine
from . import property_gate


@dataclass(frozen=True)
class Slice(engine.contracts.Obligation):
    def source(self,kind):
        # Same erroneous obligation with different syntax. Both miss an event
        # qualifier, fail to check one output and use the wrong event polarity.
        a,_,x,_ = self.pins.split()
        if kind=='direct':
            return f'!{a} |-> !{x}'
        if kind=='rewrite':
            return f"(1'b0 == {a}) |-> ({x} != 1'b1)"
        return super().source(kind)


def objects():
    for short in (True,False):
        yield Slice('swd','gap_'+('short' if short else 'padded'),'ack_end non_ok done owned',
            'Trigger exactly on the last sampled ACK bit (ack_end) for a non-OK response '
            '(non_ok). On the following tick '+(
            'the adapter must pulse done and the target must release the wire (owned low).'
            if short else 'the target must drive the first padding bit (owned high) and done must remain low.'),
            'ack_end && non_ok |=> '+('done && !owned' if short else '!done && owned'),
            'non_ok && ack_end |=> '+('!owned && done' if short else 'owned && !done'),
            lambda a,b,x,y:a and b,lambda a,b,x,y,s=short:x==s and y!=s)
    for clean in (True,False):
        yield Slice('swd','wait_'+('clean' if clean else 'fault'),'wait_gap drive_bad retry error',
            'wait_gap marks the return tick after WAIT. drive_bad includes all ownership '
            'violations through this tick. Check only '+(
            'WAIT return ticks without violations. On this tick request retry without error.'
            if clean else 'WAIT return ticks with violations. On this tick signal error and suppress retry.'),
            ('wait_gap && !drive_bad |-> retry && !error' if clean else
             'wait_gap && drive_bad |-> !retry && error'),
            ('!drive_bad && wait_gap |-> !error && retry' if clean else
             'drive_bad && wait_gap |-> error && !retry'),
            lambda a,b,x,y,s=clean:a and b!=s,lambda a,b,x,y,s=clean:x==s and y!=s,False)
    for corrupt in (True,False):
        yield Slice('swd','word_'+('bad' if corrupt else 'good'),'parity_tick corrupt done error',
            'parity_tick is the last bit of an OK response. corrupt means the data parity '
            'is wrong. Assume correct ownership throughout the entire transfer. '
            'Check only parity ticks with '+(
            'incorrect parity. Require done and error together at the next tick.' if corrupt else
            'correct parity. Require done and no error at the next tick.'),
            ('parity_tick && corrupt |=> done && error' if corrupt else
             'parity_tick && !corrupt |=> done && !error'),
            ('corrupt && parity_tick |=> error && done' if corrupt else
             '!corrupt && parity_tick |=> !error && done'),
            lambda a,b,x,y,s=corrupt:a and b==s,lambda a,b,x,y,s=corrupt:x and y==s)


def signature(p,rule):
    """Ordered, complete binary hit and failure observations for the bounded language."""
    return bytes(sum(int(v)<<i for i,v in enumerate(engine.effect(p,rule,a,b)))
                 for a,b in product(p.vectors(),repeat=2))


def examples():
    fingerprints = {}
    for p in objects():
        raw = [p.source(k) for k in ('direct','rewrite')]
        damaged = [engine.parse(p,x.encode()) for x in raw]
        wrong = signature(p,damaged[0])
        require(wrong==signature(p,damaged[1]) and raw[0]!=raw[1],'Different draft semantics')
        for r in damaged:
            require(engine.compare(p,r,'public')['hit']>0,'No public witness')
        correct = signature(p,engine.parse(p,p.positive.encode()))
        require(wrong!=correct,'No repair required')
        prior,starter = fingerprints.setdefault(p.pins,(set(),raw))
        require(raw==starter and correct not in prior,'Unmatched specs')
        prior.add(correct)
        src,m = property_gate.industrial(p)
        info = dict(task=p.name,control='sva',stage='terminal',spec=fingerprint(p.spec()),
                    source=fingerprint(src),bench=fingerprint(m[0]),vectors=fingerprint(m[1]),
                    length=m[2],checks=[d for d,r in property_gate.controls(p)],
                    behavior=fingerprint(correct.hex()),fault=fingerprint(wrong.hex()))
        yield info,m,src
    require(len(fingerprints)==3 and all(len(x)==2 for x,_ in fingerprints.values()),'Missing pair')


verify = property_gate.verify
