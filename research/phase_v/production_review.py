"""Check the scoring decisions independently of the optimal-program search and bit masks."""
from collections import deque
from functools import lru_cache
from itertools import combinations

from research.phase_iv6.coverage import require
from task_families.production_test import design, retest, search, verify


def walk(model,root,ops):
    logs = ['']*len(model.FAULTS)
    state = root
    for word in ops:
        edge = search.step(model,state,word)
        require(edge is not None,'Illegal control')
        state,out = edge
        for row in out:
            logs = [s+str(x) for s,x in zip(logs,row,strict=True)]
    require(model.complete(state[0]),'Incomplete control')
    return state,logs


@lru_cache(maxsize=64)
def reachable(model,root):
    """Visit every reachable state and record pair distinctions on all outgoing edges."""
    pending = [root]
    graph = {}
    while pending:
        s = pending.pop()
        if s in graph:
            continue
        edges = []
        for word in model.OPS:
            edge = search.step(model,s,word)
            if edge is None:
                continue
            target,observations = edge
            separated = frozenset((i,j) for i,j in combinations(range(len(model.FAULTS)),2)
                                  if any(row[i]!=row[j] for row in observations))
            edges.append((target,separated))
            pending.append(target)
        graph[s] = edges
    # Every reachable distinction used for equivalence must extend to a complete program.
    good = {s for s in graph if model.complete(s[0])}
    while True:
        added = {s for s in graph if s not in good and any(t in good for t,_ in graph[s])}
        if not added:
            break
        good.update(added)
    require(len(good)==len(graph),'A reachable state cannot return')
    return graph


@lru_cache(maxsize=128)
def obligations(job):
    m = job.model
    root = search.initial(m)
    classes = None
    if isinstance(job,retest.Log):
        after,logs = walk(m,root,job.prefix)
        if not job.restart:
            root = after
        ids = [i for i,s in enumerate(logs) if s==job.observed]
        require(ids,'No possible source')
        graph = reachable(m,root)
        possible = set().union(*(pairs for edges in graph.values() for t,pairs in edges))
        pairs = frozenset(set(combinations(ids,2)) & possible)
        # Equivalence is agreement on all reachable outgoing observations.
        classes = []
        remaining = set(ids)
        for i in ids:
            if i in remaining:
                same = [j for j in ids if j in remaining and (i,j) not in pairs]
                classes.append([m.FAULTS[j] for j in same])
                remaining.difference_update(same)
    else:
        ids = [i for i,name in enumerate(m.FAULTS) if name=='clean' or name in job.faults]
        pairs = frozenset((i,j) for i,j in combinations(ids,2) if i==0 or job.objective=='isolate')
        graph = reachable(m,root)
    # BFS on the set of pairs still indistinguishable after the current prefix.
    queue = deque([(root,pairs,0)])
    visited = set()
    while queue:
        state,unresolved,depth = queue.popleft()
        if not unresolved and m.complete(state[0]):
            return root,pairs,classes,depth
        if (state,unresolved) in visited:
            continue
        visited.add((state,unresolved))
        for target,hit in graph[state]:
            queue.append((target,unresolved-hit,depth+1))
    raise ValueError('No joint witness')


def inspect(job,text):
    raw = text.encode()
    model = job.model
    root,pairs,classes,bound = obligations(job)
    try:
        if classes is not None:
            reported,ops = job.parse(raw)
        else:
            ops,_ = design.parse(job,raw)
        _,outputs = walk(model,root,ops)
    except ValueError as error:
        return dict(invalid=str(error),reward=None)
    separated = [(i,j) for i,j in sorted(pairs) if outputs[i]!=outputs[j]]
    facts = dict(separated=len(separated),required=len(pairs),within_budget=len(ops)<=bound)
    if classes is not None:
        facts.update(groups_match=reported==classes)
    ok = len(separated)==len(pairs) and facts.get('groups_match',True) and len(ops)==bound
    return dict(reward=int(ok),length=len(ops),minimum=bound,coverage=facts,
                separated_pairs=separated,samples=outputs)


def bench(job,text):
    if isinstance(job,retest.Log):
        _,ops = job.parse(text.encode())
        paths = job.paths(ops)
    else:
        ops,_ = design.parse(job,text.encode())
        paths = [ops]
    return verify.hardware(job.model,paths)


def subsequence(candidate,sequence):
    it = iter(sequence)
    return all(x in it for x in candidate)


def reduction(job,text):
    """Minimum order-preserving deletion repair, holding a submitted class table fixed."""
    root,pairs,classes,bound = obligations(job)
    if classes is not None:
        reported,ops = job.parse(text.encode())
        if reported!=classes:
            return dict(status='wrong_classes')
        choices = job.answers
    else:
        ops,_ = design.parse(job,text.encode())
        choices = search.solutions(job.model,job.pairs)
    # Identical controller/device state and identical pending obligations have
    # identical futures in the unprocessed suffix. Keep one cheapest witness.
    live = {(root,pairs):()}
    for k,op in enumerate(ops):
        nxt = live.copy()
        for (state,missing),positions in live.items():
            edge = search.step(job.model,state,op)
            if edge is None:
                continue
            dest,out = edge
            left = frozenset((a,b) for a,b in missing if not any(r[a]!=r[b] for r in out))
            key = dest,left
            kept = positions+(k,)
            if key not in nxt or (len(kept),kept)<(len(nxt[key]),nxt[key]):
                nxt[key] = kept
        live = nxt
    best = min(((len(path),path) for (state,left),path in live.items()
                if not left and job.model.complete(state[0])),default=None)
    require(best and best[0]>=bound,'Input was not a separating production test')
    optimal = best[0]==bound
    alternatives = sum(subsequence(choice,ops) for choice in choices)
    require(optimal==bool(alternatives),'Subsequence and complete answer set disagree')
    shortened = tuple(ops[i] for i in best[1])
    _,logs = walk(job.model,root,shortened)
    require(all(logs[a]!=logs[b] for a,b in pairs),'Deletion broke separation')
    return dict(status='deletion' if optimal else 'rewrite',length=best[0],
                keep=list(best[1]),optimal_subsequences=alternatives)
