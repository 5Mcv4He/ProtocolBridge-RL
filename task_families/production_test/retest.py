"""Diagnose a partial chip log and extend it, optionally after full reinitialization."""
from collections import deque
from dataclasses import dataclass
from functools import cached_property,lru_cache
from itertools import combinations
import json

from research.phase_ii.audit import require
from . import design,search

# Schedules are stimulus, not reference continuations. Sample both the
# expected stream and selected deviating streams.
PREFIXES = {
    design.memory: [('U+',),('U1','UR'),('U1','U+'),('D1','UR')],
    design.retention: [tuple(p) for p in ('TIPWRU','HSIPWRU','HTIPWRU')],
}
STARTS = ('blank',)


@lru_cache(maxsize=64)
def distinguishable(model,root):
    # A pair is separable iff some legal continuation leads to a differing
    # sample. Here every reachable controller state can return to idle.
    _,edges = search.graph(model)
    pairs = tuple(combinations(range(len(model.FAULTS)),2))
    seen = {root}
    queue = deque([root])
    diff = set()
    while queue:
        state = queue.popleft()
        for target,rows in edges[state].values():
            diff.update((a,b) for a,b in pairs if any(r[a]!=r[b] for r in rows))
            if target not in seen:
                seen.add(target)
                queue.append(target)
    return frozenset(diff)


def history(model,ops):
    state = search.initial(model)
    samples = search.observe(model,ops)
    for op in ops:
        state,_ = search.step(model,state,op)
    return state,tuple(''.join(str(row[i]) for row in samples) for i in range(len(model.FAULTS)))


@dataclass(frozen=True)
class Log:
    model: object
    prefix: tuple
    observed: str
    restart: bool

    @property
    def family(self):
        return self.model.NAME

    @property
    def name(self):
        code = ''.join(self.prefix).replace('+','p').replace('-','m')
        mode = 'cold' if self.restart else 'warm'
        return f'{self.family}_retest_{code}_{self.observed}_{mode}_v1'

    @cached_property
    def diagnosis(self):
        state,logs = history(self.model,self.prefix)
        root = search.initial(self.model) if self.restart else state
        ids = tuple(i for i,text in enumerate(logs) if text==self.observed)
        require(ids,'Impossible measurement')
        diff = distinguishable(self.model,root)
        pairs = tuple(pair for pair in combinations(ids,2) if pair in diff)
        return root,ids,pairs

    @property
    def answers(self):
        state,_,pairs = self.diagnosis
        return search.solutions(self.model,pairs,state)

    @property
    def classes(self):
        _,ids,pairs = self.diagnosis
        groups = {}
        for i in ids:
            leader = next((a for a in ids if a<i and (a,i) not in pairs),i)
            groups.setdefault(leader,[]).append(self.model.FAULTS[i])
        return list(groups.values())

    def spec(self):
        start = ('Reinitialize every bit and the controller to the specified starting state.'
                 if self.restart else 'Keep all resulting state. Do NOT reset or insert idle cycles.')
        return f"""Diagnose a device and plan its shortest retest.
{self.model.TEXT}

Hypotheses in order: {', '.join(self.model.FAULTS)}. Clean means no fault.
From power-on, instructions {' '.join(self.prefix)} returned {self.observed} in order.
The same permanent fault, if present, remains throughout the test.
Before retesting: {start}

Write diagnosis.json as a two-element JSON array [classes,program].
classes lists ALL hypotheses matching the original log, grouped by
identical responses to EVERY possible legal retest. Use one array
of names per group, including singleton groups. Order names and groups
by first appearance in the hypothesis list.
program is one JSON array of instructions from {', '.join(self.model.OPS)}.
Find a shortest fixed retest distinguishing every pair of groups by
observed bit stream, even if several names share a group. Return an
empty program only if no separation is needed. Count new instructions
only. At most 24 instructions. Use at most 512 ASCII bytes.
"""

    def source(self,origin):
        require(origin=='blank','Unknown start')
        return '[[],[]]\n'

    def parse(self,raw):
        require(0<len(raw)<=512 and raw.isascii(),'File size')
        try:
            payload = json.loads(raw.decode('ascii'))
        except RecursionError as exc:
            raise ValueError('Excessive nesting') from exc
        require(type(payload)==list and len(payload)==2,'Expected groups and program')
        groups,ops = payload
        require(type(groups)==list and all(type(g)==list and g and
                all(type(t)==str and t in self.model.FAULTS for t in g) for g in groups),'Bad group')
        names = [t for g in groups for t in g]
        require(len(set(names))==len(names),'Repeated hypothesis')
        require(type(ops)==list and len(ops)<=24 and
                all(type(t)==str and t in self.model.OPS for t in ops),'Bad program')
        return groups,tuple(ops)

    def paths(self,ops):
        return (self.prefix,ops) if self.restart else (self.prefix+ops,)

    def classify(self,groups,ops):
        state,ids,pairs = self.diagnosis
        limit = len(search.shortest(self.model,pairs,state)[0])
        responses = []
        for op in ops:
            target = search.step(self.model,state,op)
            require(target is not None,'Illegal control')
            state,rows = target
            responses.extend(rows)
        require(self.model.complete(state[0]),'Incomplete retest')
        return dict(groups_match=groups==self.classes,separated=search.improves(responses,pairs).bit_count(),
                    required=len(pairs),within_budget=len(ops)<=limit)


def objects():
    for model,programs in PREFIXES.items():
        for prefix in programs:
            _,logs = history(model,prefix)
            for text in sorted(set(logs)):
                if 2<=logs.count(text)<len(logs):
                    for reset in (False,True):
                        yield Log(model,prefix,text,reset)
