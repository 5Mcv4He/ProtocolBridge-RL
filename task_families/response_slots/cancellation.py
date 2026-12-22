"""Burst lifetime experiments with a visible mid-test cancellation."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product

from . import probes

OPS = 'AB01C'
STARTS = ('blank','debug')
PROFILES = tuple(product((False,True), repeat=2))
LIMIT = 6


@dataclass(frozen=True)
class Job:
    goal: str
    both: bool
    family = 'burst_cancellation'

    @property
    def name(self):
        return f'{self.family}_{self.goal}_{"dual" if self.both else "single"}_v1'

    def spec(self):
        mode = ('The first two commands must allocate both tags.' if self.both
                else 'Use only tag 0. B and 1 are forbidden.')
        aim = dict(progress='only the advance fault. Masking must not matter',
                   reset='only the reset fault. Advancement must not matter',
                   joint='both faults jointly. Produce four distinct output traces')[self.goal]
        return f"""Write a shortest nonempty test in stimulus.json. Use an ASCII JSON array
of at most {LIMIT} single-character strings from A,B,0,1,C. At most 256 bytes.
Compare four devices, one for each combination of two independent faults.
Start empty. A and B allocate two-beat reads on tags 0 and 1 respectively.
Allocate only if that tag is free in ALL devices. 0 and 1 return one normal
data beat for that tag. Return only when owned by the fault-free device.
C synchronously cancels everything, even if some devices are still busy.
Include an allocation and finish empty in the fault-free device. {mode}
Observe the two ownership bits before each clock edge and once more at
idle after the test. On each return also observe last, high exactly when
this beat completes the burst. A completed burst releases its tag.
Advance fault: the address advances but the remaining count never drops
below two, so returns cannot complete the burst. Reset fault: during C
the pre-edge ownership bits are visible instead of zero. All devices
clear ownership on the edge of C. No other operations occur.
Distinguish {aim}. Different values of the requested fault(s) must
produce different traces. Count only commands. Longer solutions fail.
"""

    def source(self,origin):
        if origin not in STARTS:
            raise ValueError('Unknown start')
        return probes.encode([] if origin=='blank' else list('A0'))


def objects():
    for both, goal in product((False,True),('progress','reset','joint')):
        yield Job(goal,both)


def stimulus(word):
    rst = (1,0,0,0,0,0,0,0)
    return [rst]+[rst if c=='C' else probes.drive(probes.design.BURST,c,i)
                  for i,c in enumerate(word,1)]+[(0,)*8]


def schedule(word):
    """Predict separating events without reference to any RTL or the signal simulator."""
    if not 1<=len(word)<=LIMIT or not any(c in ('A','B') for c in word):
        return None
    ever, remaining = set(), {}
    completed = cancelled = stale = False
    for c in word:
        if c=='C':
            cancelled |= bool(remaining)
            stale |= bool(ever)
            ever.clear()
            remaining.clear()
        elif c in 'AB':
            tag = int(c=='B')
            if tag in ever:
                return None
            ever.add(tag)
            remaining[tag] = 2
        elif c in '01':
            tag = int(c)
            if tag not in remaining:
                return None
            remaining[tag] -= 1
            if not remaining[tag]:
                completed = True
                del remaining[tag]
        else:
            return None
    if remaining:
        return None
    if not completed:
        return 'reset' if cancelled else 'none'
    return 'joint' if cancelled else 'partial' if stale else 'progress'


def allowed(word,both):
    return set(word[:2])=={'A','B'} if both else not set(word).intersection('B1')


@lru_cache(None)
def legal():
    return tuple((word,event) for n in range(1,LIMIT+1) for word in product(OPS,repeat=n)
                 if (event:=schedule(word)) is not None)


@lru_cache(None)
def solutions(job):
    valid = [word for word,event in legal() if allowed(word,job.both) and event==job.goal]
    return tuple(w for w in valid if len(w)==len(valid[0]))
