"""Explore a product machine with one copy per physical hypothesis."""
from collections import deque
from functools import lru_cache
from itertools import combinations

from research.phase_ii.audit import require


def initial(model):
    return 0,(model.INITIAL,)*len(model.FAULTS)


def micro(model,states,cmd):
    outputs = tuple(model.tick(f,s,cmd) for f,s in zip(model.FAULTS,states,strict=True))
    updated,values = zip(*outputs)
    require(all((v is None)==(values[0] is None) for v in values),'Observation drift')
    return updated,values


@lru_cache(maxsize=8192)
def step(model,state,op):
    phase,machines = state
    next_phase = model.advance(phase,op)
    if next_phase is None:
        return None
    samples = []
    for cmd in model.pins(op):
        machines,values = micro(model,machines,cmd)
        if values[0] is not None:
            samples.append(values)
    return (next_phase,machines),tuple(samples)


@lru_cache(maxsize=16)
def graph(model):
    root = initial(model)
    paths = {root:()}
    edges = {}
    for state in walk(root,model,paths):
        edges[state] = {op:step(model,state,op) for op in model.OPS if step(model,state,op) is not None}
    return paths,edges


def walk(root,model,paths):
    pending = deque([root])
    while pending:
        state = pending.popleft()
        yield state
        for op in model.OPS:
            result = step(model,state,op)
            if result and result[0] not in paths:
                paths[result[0]] = paths[state]+(op,)
                pending.append(result[0])


def obligations(model,faults,isolate):
    indices = [0]+[model.FAULTS.index(k) for k in faults]
    return tuple((a,b) for a,b in combinations(indices,2) if isolate or a==0)


def improves(rows,pairs):
    return sum(1<<k for k,(a,b) in enumerate(pairs) if any(r[a]!=r[b] for r in rows))


@lru_cache(maxsize=64)
def shortest(model,pairs,root=None):
    """Merge equal states and distinguished-pair masks at the same depth."""
    _,edges = graph(model)
    final = (1<<len(pairs))-1
    start = (root or initial(model),0)
    seen = {start}
    layer = {start:(1,())}
    while layer:
        valid = [(n,path) for ((phase,_),mask),(n,path) in layer.items()
                 if mask==final and model.complete(phase)]
        if valid:
            return valid[0][1],sum(n for n,_ in valid),len(seen)
        more = {}
        for (state,mask),(n,path) in layer.items():
            for op,(new,samples) in edges[state].items():
                key = (new,mask|improves(samples,pairs))
                if key not in seen:
                    count,witness = more.get(key,(0,path+(op,)))
                    more[key] = count+n,witness
        seen.update(more)
        layer = more
    raise ValueError('No distinguishing test')


def observe(model,program):
    state = initial(model)
    samples = []
    for op in program:
        require(op in model.OPS,'Unknown instruction')
        result = step(model,state,op)
        require(result is not None,'Illegal phase')
        state,rows = result
        samples.extend(rows)
    require(model.complete(state[0]),'Incomplete power cycle')
    return tuple(samples)


def solutions(model,pairs,root=None):
    """Recover the whole minimum answer set without expanding losing sequences."""
    first,count,_ = shortest(model,pairs,root)
    _,edges = graph(model)
    final = (1<<len(pairs))-1

    @lru_cache(None)
    def suffix(state,mask,left):
        if not left:
            return ((),) if mask==final and model.complete(state[0]) else ()
        return tuple((op,)+end for op,(target,rows) in edges[state].items()
                     for end in suffix(target,mask|improves(rows,pairs),left-1))

    words = suffix(root or initial(model),0,len(first))
    require(first in words and len(set(words))==len(words)==count,'Minimum set mismatch')
    return words
