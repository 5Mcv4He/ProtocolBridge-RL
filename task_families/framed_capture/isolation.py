"""Find a shortest input that separates exactly the requested receiver policies."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json

from research.phase_ii.audit import require
from . import design, score

STARTS = ('blank','debug')
LEVELS = ('none','write','both')
DEVICES = tuple(design.Receiver(design.AUDIO,m,False) for m in design.profiles(design.AUDIO))


def encode(word):
    return json.dumps(word,separators=(',',':'))+'\n'


@dataclass(frozen=True)
class Job:
    direct: str
    delayed: str
    family = 'stereo_isolation'

    @property
    def name(self):
        return f'{self.family}_{self.direct}_{self.delayed}_v1'

    def source(self,origin):
        require(origin in STARTS,'Unknown start')
        return encode([] if origin=='blank' else [9,9,9,9,0])

    def spec(self):
        return f"""Calibrate eight stereo receivers using ONE shared stream. Write stimulus.json,
an ASCII JSON array [a,b,c,d,mask] of five integers, at most 128 bytes.
Run lengths a,b,c,d are each 7, 8 or 9. Drive channel select ws as a zeros,
b ones, c zeros and d ones. Send a valid data bit every tick. Bits repeat
0001101011110010 starting with the first character. mask is 0 to 7,
with clear asserted on the final tick for bit 0, penultimate tick for
bit 1 and third from last for bit 2. All other clears and all takes are
zero. The fixture adds a reset before the stream and one idle tick after.

Each device has three independent rules. Direct uses current ws, delayed
uses previous ws (initially zero). Group bits into bytes MSB first.
On effective channel change discard any partial byte and start at the
current bit. A complete left (0) byte replaces the saved left byte.
A complete right (1) byte consumes a saved left if present to make one
pair, left byte high. Otherwise ignore that right byte. The first pair
fills an empty mailbox. An unread collision drops the new pair or
overwrites the old pair (write rule). A collision sets sticky lost.
Clear resets lost. When both occur, either loss wins or clear wins
(priority rule). Initially everything is empty and zero.

Observe all ticks immediately before each edge: full, lost, stored pair
(zero if empty) and publish (one exactly when writing on this edge).
Each device must publish at least once. Separate direct from delayed.
Within each alignment separate exactly the rules requested below.
none means identical traces within that alignment. write means split by
write rule only. both means all four traces must be distinct.
Direct: {self.direct}. Delayed: {self.delayed}.
Minimize a+b+c+d subject to these conditions. Any optimum is accepted.
"""


def objects():
    return [Job(*levels) for levels in product(LEVELS,repeat=2)]


def programs():
    for sizes in product((7,8,9),repeat=4):
        for mask in range(8):
            yield (*sizes,mask)


def observe(word):
    n = sum(word[:4])
    ws = ''.join(str(i%2)*size for i,size in enumerate(word[:4]))
    seq = [(1,0,0,0,0,0)]
    seq.extend((0,1,int(bit),int('0001101011110010'[i%16]),0,(word[4]>>(n-i-1))&1)
               for i,bit in enumerate(ws))
    seq.append((0,)*6)
    return seq,[list(score.predict(d,seq)) for d in DEVICES]


def partition(word):
    _,traces = observe(word)
    if any(not any(x[-1] for x in t) for t in traces):
        return None
    by_mode = {d.mode:t for d,t in zip(DEVICES,traces,strict=True)}
    if any(x==y for i,x in by_mode.items() for j,y in by_mode.items()
           if i.startswith('direct') and j.startswith('delayed')):
        return None
    result = []
    for align in ('direct','delayed'):
        signatures = {tuple(t) for k,t in by_mode.items() if k.startswith(align)}
        if len(signatures)==2:
            for rule in ('drop','replace'):
                require(by_mode[f'{align}_{rule}_clear']==by_mode[f'{align}_{rule}_loss'],
                        'Unexpected priority-only split')
        result.append({1:'none',2:'write',4:'both'}[len(signatures)])
    return Job(*result)


def arithmetic(word):
    # No bit simulation. Each run has fewer than 16 ticks, hence at most one byte.
    a,b,c,d,mask = word
    levels = []
    for lag in (0,1):
        left = a+lag>=8
        full = left and b>=8
        available = c>=8 or (left and not full)
        second = available and d-lag>=8
        if not full and not second:
            return None
        if full and second:
            # Collision is on the eighth effective right bit.
            levels.append('both' if mask & (1<<(d-lag-8)) else 'write')
        else:
            levels.append('none')
    # First publication on either right run differs by one tick between alignments.
    return Job(*levels)


@lru_cache(None)
def solutions(job):
    valid = [w for w in programs() if arithmetic(w)==job]
    minimum = min(sum(w[:4]) for w in valid)
    return tuple(w for w in valid if sum(w[:4])==minimum)
