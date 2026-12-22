"""Short, fully drained experiments on ordered and tagged response interfaces."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
import json

from . import design, score

STARTS = ('blank', 'debug')
OPS = {design.READ: ('A','W','O','E','R','X'),
       design.BURST: ('A','B','0','1','E','F','x','y','e','f')}
LIMIT = {design.READ: 8, design.BURST: 6}
GOALS = ('admission', 'error', 'joint')
TEXT = {
    design.READ: """An ordered read bridge has two slots. Every A or X requests byte address
16+i, where i is the cycle number starting at 1. An accepted request owns
a slot through response retirement. The oldest enters setup on the next
cycle if previously empty. Setup always advances to access. O or E in
access produces a response starting the next cycle. While a response is
present there is no APB transfer. R or X retires it. If another request
remains or arrives at retirement, its setup begins on the next cycle.
A raises arvalid. W drives no controls. O raises pready, E raises pready
and pslverr. R raises rready. X raises rready and arvalid. Unmentioned
controls are zero. Every cycle araddr=16+i, prdata=128+i.
Admit timing: arready indicates space before the edge (fixed), or also
when retiring this cycle (reuse). Error handling: return zero or forward
prdata on E. On O always forward prdata. Hold data and error until retired.
Observe arready, psel (setup or access), penable (access), head paddr,
rvalid, rdata and rerr. Inactive address and response fields are zero.
Legal test: request only if accepted in ALL devices. Complete only in
access. Retire only with a response. Include at least one request.""",
    design.BURST: """A and B request two-beat bursts on tags 0 and 1. Base address=16+i
where i is the cycle number starting at 1. Beat addresses are base, base+4.
Only request an unused tag in all devices. A return identifies a tag by
rid. Return 0 or 1 for a normal beat on that tag. E and F are error beats
on 0 and 1. Each return also presents tag=rid on the request port with
req=0. The versions x,y,e,f respectively do the same as 0,1,E,F except
tag=1-rid. During an allocation beat=0, rid=0 and err=0. Always two=1.
At least one device must own the returning tag. With no ownership a beat
is orphaned and changes nothing. A final beat releases only its tag.
Error handling: abort on the first error beat or drain both beats.
Admit timing: ready depends on the presented tag even if req=0. It is high
for a free tag (fixed), or also when that tag retires now (reuse).
Observe ready, orphan, last, address and pre-edge owned bits. Only an
owned return drives address and can assert last (exactly at termination).
Other unmentioned pins are zero. Include at least one request."""
}


def drive(family, op, i):
    if family == design.READ:
        return (0, int(op in 'AX'), 16+i, int(op in 'OE'), 128+i, int(op=='E'), int(op in 'RX'))
    req = int(op in 'AB')
    rid = int(op in '1Fyf')
    tag = int(op=='B') if req else rid ^ int(op in 'xyef')
    return (0, req, tag, 1, 16+i, 1-req, rid, int(op in 'EFef'))


@lru_cache(None)
def devices(family):
    return tuple(design.Endpoint(family, mode, False) for mode in design.modes(family))


def observe(family, program):
    seq = [(1,)+(0,)*(len(devices(family)[0].inputs)-1)]
    seq.extend(drive(family, op, i) for i, op in enumerate(program, 1))
    seq.append((0,)*(len(seq[0])))
    return seq, [list(score.predict(d,seq)) for d in devices(family)]


def distinguish(streams):
    # Device order: reuse/first, reuse/second, fixed/first, fixed/second.
    return {(i,j) for i,j in combinations(range(4), 2) if streams[i]!=streams[j]}


def expected(goal):
    return {(i,j) for i,j in combinations(range(4), 2)
            if goal=='joint' or (i//2!=j//2 if goal=='admission' else i%2!=j%2)}


def evaluate(family, program):
    if not any(op in 'AB' for op in program):
        return None
    seq, streams = observe(family,program)
    live = list(zip(*streams, strict=True))
    for i, op in enumerate(program, 1):
        if family == design.READ:
            if (op in 'AX' and not all(s[0] for s in live[i]) or
                    op in 'OE' and not all(s[2] for s in live[i]) or
                    op in 'RX' and not all(s[4] for s in live[i])):
                return None
        elif op in 'AB':
            if not all(s[0] for s in live[i]):
                return None
        elif all(s[1] for s in live[i]):
            return None
    if not all(y == (1,)+(0,)*(len(y)-1) for y in live[-1]):
        return None
    return distinguish(streams)


def encode(program):
    return json.dumps(program,separators=(',',':'))+'\n'


@dataclass(frozen=True)
class Job:
    base: str
    goal: str
    overlap: bool = False

    @property
    def family(self):
        return 'ordered_probe' if self.base==design.READ else 'tagged_probe'

    @property
    def name(self):
        return self.family+'_'+self.goal+('_overlap' if self.overlap else '')+'_v1'

    def spec(self):
        aim = dict(admission='admission timing only. Devices with the same timing must look identical',
                   error='error handling only. Devices with the same error policy must look identical',
                   joint='both rules jointly. All four devices must look different')[self.goal]
        extra = 'The first two commands must allocate both tags. ' if self.overlap else ''
        return f"""Write a shortest transaction test in stimulus.json for four devices:
all combinations of two admission timings and two error policies.
{TEXT[self.base]}
Start with automatic synchronous reset to empty, then one command per
cycle. Finish empty on ALL devices. An automatic idle cycle with all
inputs low checks for drain. Compare complete outputs just before each
rising edge. State changes take effect on that edge. Reset outputs are zero.
{extra}Distinguish {aim}.
Whenever the requested rule differs the traces must differ.
Submit one nonempty ASCII JSON array of strings from {', '.join(OPS[self.base])}.
Limit 256 bytes and {LIMIT[self.base]} commands. Cost counts commands, not reset
or idle. Illegal schedules and nonminimum solutions fail.
"""

    def source(self, origin):
        if origin not in STARTS:
            raise ValueError('Unknown start')
        if origin == 'blank':
            return encode([])
        return encode(list('AWOR' if self.base==design.READ else 'Axx'))


def objects():
    for family in OPS:
        for goal in GOALS:
            yield Job(family,goal)
            if family == design.BURST:
                yield Job(family,goal,True)
