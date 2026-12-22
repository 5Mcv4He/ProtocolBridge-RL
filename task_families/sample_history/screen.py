"""Shortest production screens that hide a configuration, and diagnostic sequences."""
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
import json

from . import design as rtl
from .design import decimator, timebase, retention, require

STARTS = ('draft',)
PAIRS = tuple(combinations(range(4),2))
# The fixture only supports fixed pin words. This is part of the contract.
WORDS = {
    timebase: ((0,0,0), (0,1,0), (0,1,3), (0,1,7), (0,1,13)),
    decimator: ((0,0,0), (0,1,0), (0,1,1), (0,1,2), (0,1,8)),
    retention: (retention.IDLE, retention.DROP, (0,1,1,0,1), (0,1,0,1,2), (0,1,1,1,3)),
}
FAULTS = {
    timebase: """C accepts every valid sample using the forward distance even above 5.
D follows A except that a gap (valid low) makes the next valid
sample a first sample. The stamp is still held throughout the gap.""",
    decimator: """C truncates toward zero before saturation. D follows A but drops
a pending sample whenever valid is low.""",
    retention: """C saves cfg on every save, even without a write.
D follows A but the first unpowered cycle after running leaves
clamp low and shows the old active value on pins. It still clears
the volatile state at that edge.""",
}


def fault(d, index, state, row):
    mode = tuple(d.RULES)[int(index==1)]
    if d==timebase:
        if not row[1]:
            now = state if state is None or index!=3 else ('gap',state if type(state) is int else state[1])
            return now, (0,0,(state[1] if isinstance(state,tuple) else state) or 0)
        if isinstance(state,tuple):
            state = None
        if index==2:
            stamp = (state or 0) + ((row[2]-(state or 0))%16)
            return stamp%64,(1,0,stamp%64)
    if d==decimator:
        if index==3 and not row[1]:
            return None,(0,0,0)
        if index==2 and row[1] and state is not None:
            x = (row[2]^8)-8
            n = int((5*state-3*x)/4)
            return None,(1,min(7,max(-8,n))%16,int(n< -8 or n>7))
    if d==retention:
        if index==2 and state and not state[1] and row[1] and row[3]:
            after, out = d.step(mode,state,row)
            return (row[4], *after[1:]), out
        if index==3 and state and not state[1] and not row[1]:
            return d.step(mode,state,row)[0], (0,0,state[2])
    return d.step(mode,state,row)


@lru_cache(maxsize=65536)
def advance(d, states, word):
    nxt, out = zip(*(fault(d,i,s,WORDS[d][word]) for i,s in enumerate(states)))
    delta = sum((out[a]!=out[b])<<i for i,(a,b) in enumerate(PAIRS))
    return nxt, out, delta


def run(d, program):
    state = (None,)*4
    for word in program:
        state, out, _ = advance(d,state,word)
        yield out


def observe(d, goal, outputs):
    # Status-only acceptance fixture, never used for functional RTL grading.
    if d==timebase and goal=='screen':
        return tuple(x[:2] for x in outputs)
    return outputs


def differences(d, goal, program):
    seq = [observe(d,goal,out) for out in run(d,program)]
    return [next((i+1 for i,v in enumerate(seq) if v[a]!=v[b]),0) for a,b in PAIRS]


def accept(goal, diff):
    if goal in ('screen','full_screen'):
        return diff[0]==0 and all(diff[1:5])
    require(goal=='diagnose','Unknown activity')
    return all(diff)


@lru_cache(maxsize=8)
def shortest(d, goal):
    """Count every shortest program, including words merging into the same node."""
    initial = ((None,)*4,0)
    front = {initial:(1,())}
    seen = {initial}
    while front:
        counts, paths = defaultdict(int), {}
        total, first = 0, None
        for (states,mask),(n,path) in front.items():
            for j in range(len(WORDS[d])):
                nxt, outputs, _ = advance(d,states,j)
                y = observe(d,goal,outputs)
                diff = sum((y[a]!=y[b])<<i for i,(a,b) in enumerate(PAIRS))
                mask2 = mask | diff
                if goal!='diagnose' and mask2&1:
                    continue
                if accept(goal, [(mask2>>i)&1 for i in range(6)]):
                    total += n
                    if first is None:
                        first = path+(j,)
                    continue
                key = nxt,mask2
                if key not in seen:
                    counts[key] += n
                    paths.setdefault(key,path+(j,))
        if first:
            return first,total,len(seen)
        front = {k:(n,paths[k]) for k,n in counts.items()}
        seen.update(front)
    return None,0,len(seen)


@dataclass(frozen=True)
class Job:
    family: str
    goal: str

    @property
    def device(self):
        return next(d for d in rtl.DEVICES if self.family==d.FAMILY)

    @property
    def name(self):
        return f'{self.family}_{self.goal}_v1'

    @property
    def limit(self):
        return len(shortest(self.device,self.goal)[0])

    def spec(self):
        d = self.device
        fields = ', '.join(n for _,n in d.INPUTS)
        outputs = ', '.join(n for _,n in d.OUTPUTS)
        if self.goal=='screen' and d==timebase:
            outputs = 'event_ok and missed only. The fixture ignores stamp'
        words = '\n'.join(f'{i} -> {list(row)}' for i,row in enumerate(WORDS[d]))
        purpose = ('Keep the two approved variants A and B indistinguishable. Each of C and D '
                   'must differ from both approved variants. C and D may match each other.'
                   if self.goal=='screen' else 'Distinguish all four variants from each other.')
        rules = '\n'.join(f'{k}. {text}' for k,text in zip('AB',d.RULES.values(),strict=True))
        return f"""Production test of a clocked device. {purpose}
Issue the same fixed program on all four variants. Start from reset
(empty history, no saved data). Reset is automatic and not a program word.
Capture outputs immediately before each rising edge, before state updates.

{d.TEXT}
{rules}
{FAULTS[d]}

Commands encode [{fields}]. Each number is the unsigned bit pattern.
{words}

Observe {outputs}. Submit stimulus.json as [program, differences].
program is a list of 1 to {self.limit} command indices. For each pair
AB, AC, AD, BC, BD, CD in order, give the first cycle with any observed
output difference, numbered from 1. Use 0 if none. differences must
contain exactly these six integers. Use ASCII JSON up to 1024 bytes.
"""

    def source(self,k):
        require(k in STARTS, 'Unknown start')
        # Incomplete commissioning check with a gap or a power interruption.
        prefix = {timebase:[3,0], decimator:[4,0], retention:[0,0,1]}[self.device]
        return json.dumps([prefix,differences(self.device,self.goal,prefix)])+'\n'


def objects():
    for d in rtl.DEVICES:
        for goal in ('screen','diagnose'):
            yield Job(d.FAMILY,goal)


def parse(job,raw):
    require(0<len(raw)<=1024 and raw.isascii(), 'Invalid stimulus')
    try:
        data = json.loads(raw.decode('ascii'))
    except RecursionError as exc:
        raise ValueError('Invalid nesting') from exc
    require(type(data) is list and len(data)==2 and all(type(x) is list for x in data),'Expected two arrays')
    words, diff = data
    require(1<=len(words)<=job.limit and len(diff)==6 and
            all(type(x) is int and 0<=x<len(WORDS[job.device]) for x in words) and
            all(type(x) is int and 0<=x<=len(words) for x in diff), 'Illegal test')
    return words,diff


def classify(job,words,labels):
    diff = differences(job.device,job.goal,words)
    return dict(predicted=labels==diff, separated=bool(accept(job.goal,diff)))
