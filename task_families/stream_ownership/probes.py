"""Minimum nonadaptive production tests for four possible hardware controllers."""
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations,product
import json

from . import design as rtl
from .design import FORK,JOIN,RULES,require,Stream

PAIRS = tuple(combinations(range(4),2))
STARTS = ('generate',)


def alphabet(family):
    # Data is outside the control signature. Restrict the fixture to zero data.
    if family == FORK:
        return tuple((0,p,d,0,r) for p,d,r in product(range(2),range(4),range(4)))
    return tuple((0,v,l,0,a) for v,l,a in product(range(4),range(4),range(2)))


def advance(family,index,state,row):
    """Independent compressed controller model. No payload or HDL helper state."""
    if family == FORK:
        _,offer,dest,_,ready = row
        owed = state
        transfer = owed & ready
        if index==2 and transfer!=owed:
            transfer = 0
        if index==3 and transfer:
            transfer = owed
        accept = int(bool(offer and dest and (not owed or index!=1 and transfer==owed)))
        return dest if accept else owed-transfer,4*accept+transfer
    _,valid,last,_,grant = row
    # State 0/1 means unlocked with preferred port i. 2/3 means locked on i-2.
    if not grant:
        return state,0
    if state>=2:
        selected = valid & (1<<(state-2))
    elif valid!=3:
        selected = valid
    else:
        selected = (1,2,1<<state,1<<state)[index]
    if selected:
        port = selected-1
        if not selected & last:
            state = 2+port
        else:
            state = (0,0,1-port,port)[index]
    return state,selected


def initial(family):
    return (0,0,0,int(family==JOIN))


@lru_cache(maxsize=32768)
def cycle(family,states,row):
    result = [advance(family,i,x,row) for i,x in enumerate(states)]
    ns,y = zip(*result)
    return ns,y,tuple(int(y[i]!=y[j]) for i,j in PAIRS)


def signatures(family,rows):
    states = initial(family)
    records = []
    for row in rows:
        states,y,_ = cycle(family,states,row)
        records.append(y)
    return [list(x) for x in zip(*records)]


@lru_cache(maxsize=4)
def shortest(family,distance):
    """Breadth-first product search with six saturated pairwise distances."""
    start = initial(family),(0,)*6
    queue = deque([(start,())])
    seen = {start}
    inputs = alphabet(family)
    while queue:
        (states,counts),path = queue.popleft()
        for row in inputs:
            next_states,_,delta = cycle(family,states,row)
            updated = tuple(min(distance,x+y) for x,y in zip(counts,delta,strict=True))
            if min(updated)==distance:
                return path+(row,),len(seen)
            node = next_states,updated
            if node not in seen:
                seen.add(node)
                queue.append((node,path+(row,)))
    raise ValueError('Infeasible signature distance')


@dataclass(frozen=True)
class Probe:
    family: str
    distance: int

    @property
    def name(self):
        return f'{self.family}_isolation_{self.distance}_v1'

    @property
    def profiles(self):
        return [Stream(self.family,rule,False) for rule in RULES[self.family]]

    def spec(self):
        extra,record = (
            ('D has elastic replacement but sends to every owed sink when ANY owed sink is ready.',
             '4*accept + sent') if self.family==FORK else
            ('D prefers the port of the most recently transferred tail in ties, initially port 1.',
             'take'))
        rows,_ = shortest(self.family,self.distance)
        rules = '\n'.join(f'{k}. {rule}' for k,rule in zip('ABC',RULES[self.family].values(),strict=True))
        fields = ', '.join(f'{name} ({w} bits)' for w,name in self.profiles[0].inputs)
        tolerance = ('even if any one observation cycle is lost' if self.distance==2
                     else 'with all observations present')
        return f"""# Identify a controller on a restricted test fixture

One of A through D is installed. Find one fixed sequence identifying it
{tolerance}. Predict all four signatures, in A,B,C,D order.

{rtl.FANOUT if self.family==FORK else rtl.MERGE}

{rules}
{extra}

The fixture resets the controller before the test. Do not include that
cycle. Submit stimulus.json as [rows, signatures]. Each row contains
unsigned integers in this order: {fields}. Reset and data (code or value)
must always be zero. All other inputs are independent. Capture outputs
immediately before each rising edge. Each signature is a list of integers
(one per row) encoding {record}. Even in the loss experiment report the
full traces. Each pair must differ at {self.distance} or more indices.
Use 1 to {len(rows)} cycles. ASCII JSON only, at most 4096 bytes.
"""

    def source(self,k):
        require(k in STARTS,'Unknown probe')
        return '[[],[[],[],[],[]]]\n'


def objects():
    for f in (FORK,JOIN):
        for d in (1,2):
            yield Probe(f,d)


def parse(job,raw):
    require(len(raw)<=4096 and raw.isascii(),'Invalid file')
    try:
        payload = json.loads(raw.decode('ascii'))
    except RecursionError as exc:
        raise ValueError('Invalid nesting') from exc
    require(type(payload)==list and len(payload)==2,'Expected rows and signatures')
    rows,labels = payload
    require(type(rows)==list and 1<=len(rows)<=len(shortest(job.family,job.distance)[0]),'Length')
    valid = alphabet(job.family)
    require(all(type(r)==list and all(type(n)==int for n in r) and tuple(r) in valid for r in rows),'Bad row')
    maximum = 7 if job.family==FORK else 3
    require(type(labels)==list and len(labels)==4 and all(type(y)==list and len(y)==len(rows) and
            all(type(n)==int and 0<=n<=maximum for n in y) for y in labels),'Bad signatures')
    return tuple(map(tuple,rows)),labels


def classify(job,rows,labels):
    expected = signatures(job.family,rows)
    margins = [sum(a!=b for a,b in zip(expected[i],expected[j],strict=True)) for i,j in PAIRS]
    return dict(predicted=expected==labels,separated=min(margins)>=job.distance)
