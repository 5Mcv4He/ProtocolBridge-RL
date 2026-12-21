"""Generate shortest pin-only diagnostics from the acknowledgement regression."""
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations,product
import json
from hashlib import sha256

from research.phase_ii.audit import require
from task_families.event_supervision import design as device,score
from task_families.event_supervision.design import WATCH

LEGAL = ('first','last')
STARTS = ('discover','extend')
FAULTS = ('extend','silent')
ACTIONS = tuple(product(range(2),repeat=3))
FAULT = ('nominal','early','priority','threshold','compound')
ZERO = (1,0,0,0,0,0)


@dataclass(frozen=True)
class Job:
    target: device.Supervisor
    goal: str

    @property
    def name(self):
        return self.target.name.removesuffix('design_v1')+self.goal+'_irq_v1'

    @property
    def family(self):
        return self.target.family

    @property
    def pairs(self):
        if self.goal=='expose':
            return ((0,1),)
        n = 5 if self.goal=='combined' else 4
        return tuple(combinations(range(n),2))

    def spec(self):
        mode,priority = self.target.mode.split('_')
        stage = ('feed' if self.family==WATCH else 'pin')
        threshold = ('A feed at age 1 is erroneously accepted without an event.'
                     if self.family==WATCH else 'Change the accepted level on the second qualifying tick instead of the third.')
        extra = ''
        if self.goal!='expose':
            extra = f"""
Priority fault: reverse the winner when event_now and ack coincide.
Threshold fault: {threshold}"""
        if self.goal=='combined':
            extra += '\nCompound fault: priority and early-ack faults together.'
        desc = self.target.spec().split('Implement the event supervisor.\n')[1].split('Use plain RTL')[0]
        return f"""# Interrupt signature experiment
{desc}
Only irq can be observed. Apply a single common sequence to the correct
device and each faulty implementation below. Each starts with one
automatic reset edge. All other behavior is as specified above.
Early-ack fault: force irq low immediately whenever ack is high.
This output fault does not alter storage.{extra}

All implementations must give pairwise distinct irq bit strings over
the entire test. Use exactly {len(shortest(self)[0])} rows, the minimum.
Each row is [tick,{stage},ack], integer bits. The harness holds enable=1,
rst=0 and mask=0 throughout these rows. Return only a JSON array of rows in
stimulus.json. You may replace any supplied rows.
"""

    def source(self,k):
        require(k in LEGAL+STARTS+FAULTS,'Unknown stimulus')
        seq = list(shortest(self,k=='last')[0])
        if k=='discover':
            seq = []
        if k=='extend':
            seq = seq[:-1]+[(0,0,0)]
            if complete(self,seq):
                seq = [(0,0,0)]+seq[:-1]
        if k=='silent':
            seq = [(0,0,0)]*len(seq)
        return json.dumps(seq,separators=(',',':'))+'\n'


def proposals():
    for p in device.objects():
        if not p.observer:
            for goal in ('expose','singles','combined'):
                yield Job(p,goal)


def parse(job,raw):
    require(0<len(raw)<=2048,'Input size')
    try:
        data = json.loads(raw.decode('ascii'))
    except (ValueError,RecursionError) as exc:
        raise ValueError('Malformed JSON') from exc
    require(type(data)is list and len(data)==len(shortest(job)[0]) and
            all(type(r)is list and len(r)==3 and all(type(b)is int and b in (0,1) for b in r)
                for r in data),'Invalid cycle list')
    return [tuple(r) for r in data]


def drive(a):
    tick,stim,ack = a
    return 0,1,tick,stim,ack,0


def simulate(p,kind,state,row):
    if kind in ('priority','compound'):
        mode,priority = p.mode.split('_')
        p = device.Supervisor(p.family,mode+('_clear' if priority=='set' else '_set'),False)
    nxt,y = score.step(p,state,row)
    rst,en,tick,x,ack,mask = row
    if kind=='threshold' and not rst and en and tick:
        if p.family==WATCH:
            if x and state[0]==4:
                nxt,y = score.step(p,(3,state[1]),row)
                y = (0,*y[1:])
        else:
            (level,history),pending = state
            if history and x!=level:
                nxt,y = score.step(p,((level,history*2),pending),row)
    if kind in ('early','compound') and ack:
        y = (*y[:-1],0)
    return nxt,y


def initial(job):
    return (score.initial(job.target),)*len(FAULT),job.pairs


@lru_cache(maxsize=4096)
def transition(target,states,a):
    row = drive(a)
    updates = [simulate(target,k,s,row) for k,s in zip(FAULT,states,strict=True)]
    return tuple(t[0] for t in updates),tuple(t[1][-1] for t in updates)


def advance(job,node,a):
    states,left = node
    updated,irq = transition(job.target,states,a)
    return updated,tuple((i,j) for i,j in left if irq[i]==irq[j])


def complete(job,seq):
    node = initial(job)
    for a in seq:
        node = advance(job,node,a)
    return not node[1]


@lru_cache(maxsize=64)
def shortest(job,reverse=False):
    node = initial(job)
    queue = deque([(node,())])
    seen = {node}
    while queue:
        node,path = queue.popleft()
        for a in ACTIONS[::-1] if reverse else ACTIONS:
            nxt = advance(job,node,a)
            if not nxt[1]:
                return path+(a,),len(seen)
            if nxt not in seen:
                queue.append((nxt,path+(a,)))
                seen.add(nxt)
    raise ValueError('Indistinguishable interrupt signatures')


@lru_cache(maxsize=64)
def language(job):
    """Count accepted minimum tests and fingerprint their ordered decision tree."""
    @lru_cache(None)
    def visit(node,left):
        if not left:
            return (1,b'1') if not node[1] else (0,b'0')
        branches = [visit(advance(job,node,a),left-1) for a in ACTIONS]
        return sum(n for n,h in branches),sha256(b''.join(h for n,h in branches)).digest()
    length = len(shortest(job)[0])
    count,h = visit(initial(job),length)
    return dict(length=length,accepted=count,total=8**length,tree=h.hex())


def partition():
    first = {}
    for j in proposals():
        data = language(j)
        k = data['length'],data['tree']
        yield j,dict(data,representative=first.setdefault(k,j.name),task=j.name)


def objects():
    for j,r in partition():
        if j.name==r['representative']:
            yield j
