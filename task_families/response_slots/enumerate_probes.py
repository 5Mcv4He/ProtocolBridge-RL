"""Second calculation from transaction obligations, independent of signal prediction."""
from functools import lru_cache
from . import probes as p


def bridge(phase, used):
    # Supply next phase and count. The timing fork can be visible on
    # retirement even if no master is offering a new address.
    if used < 2:
        yield 'A', ('setup' if not used else 'access' if phase=='setup' else phase,
                    used+1), False, False
    yield 'W', ('access' if phase=='setup' else phase, used), False, False
    if phase == 'access':
        for cmd in 'OE':
            yield cmd, ('response', used), False, cmd=='E'
    elif phase == 'response':
        yield 'R', ('setup' if used==2 else 'idle', used-1), used==2, False
        if used==1:
            yield 'X', ('setup', 1), False, False


def tagged(a, b):
    # Each tag has either no beats left, both, the second beat only or
    # the second beat pending only for devices that ignore an error.
    for tid, state in enumerate((a,b)):
        def change(value):
            return (a,value) if tid else (value,b)
        if not state:
            yield 'AB'[tid], change(2), False, False
            continue
        for cmd in ('0Exe' if not tid else '1Fyf'):
            early = state==2 and cmd in 'EFef'
            # Bit 0 sees an abort-policy retirement and bit 1 a drain-policy one.
            timing = {2: int(early), 1: 3, -1: 2}[state] if cmd in '01EF' else 0
            new = -1 if early else 1 if state==2 else 0
            yield cmd, change(new), timing, early


@lru_cache(None)
def programs(family):
    ordered = family == p.design.READ
    step = bridge if ordered else tagged
    empty = ('idle',0) if ordered else (0,0)
    def visit(prefix, state, allocate, fault):
        if state == empty and prefix and any(c in 'AB' for c in prefix):
            yield prefix, (3*int(allocate) if ordered else allocate), fault
        if len(prefix) == p.LIMIT[family]:
            return
        for op, new, release, error in step(*state):
            yield from visit(prefix+(op,), new, allocate | release, fault or error)
    return tuple(visit((),empty,False,False))


@lru_cache(None)
def solutions(job):
    # For abort on an error with the same request tag, readiness depends
    # on both policies. The two sets of traces can share only three classes.
    valid = [word for word, mask, error in programs(job.base)
             if mask == (0 if job.goal=='error' else 3) and error == (job.goal!='admission')
             and (not job.overlap or set(word[:2])=={'A','B'})]
    n = min(map(len,valid))
    return tuple(w for w in valid if len(w)==n)
