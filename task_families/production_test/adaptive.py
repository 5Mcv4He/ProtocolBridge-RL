"""Conditional production tests. A path table must implement one causal tester."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json

from research.phase_ii.audit import require
from . import design, search

STARTS = ('blank', 'fixed')


def indices(c):
    return (0,) + tuple(c.model.FAULTS.index(k) for k in c.faults)


@lru_cache(maxsize=32)
def frontier(c):
    """One witness per nondominated vector of path lengths, not one per program."""
    require(c.objective == 'isolate', 'Need pairwise isolation')
    _, edges = search.graph(c.model)

    @lru_cache(None)
    def plans(state, group, left):
        if len(group) == 1 and c.model.complete(state[0]):
            return {(0,): ((),)}
        if not left:
            return {}
        best = {}
        for op, (target, reads) in edges[state].items():
            bins = {}
            for i in group:
                bins.setdefault(tuple(row[i] for row in reads), []).append(i)
            branches = [plans(target, tuple(g), left - 1) for g in bins.values()]
            for choices in product(*(b.values() for b in branches)):
                rows = {i: (op,) + tail for g, paths in zip(bins.values(), choices, strict=True)
                        for i, tail in zip(g, paths, strict=True)}
                table = tuple(rows[i] for i in group)
                cost = tuple(map(len, table))
                if any(dominates(old, cost) for old in best):
                    continue
                for old in list(best):
                    if dominates(cost, old):
                        del best[old]
                best[cost] = table
        return best

    return plans(search.initial(c.model), indices(c), c.limit)


def dominates(a, b):
    return all(x <= y for x, y in zip(a, b, strict=True))


def total(weights, lengths):
    return sum(w * n for w, n in zip(weights, lengths, strict=True))


@dataclass(frozen=True)
class Lot:
    base: design.Contract
    frequent: str

    def __post_init__(self):
        require(self.base.objective == 'isolate' and self.frequent in self.hypotheses,
                'Invalid lot')

    @property
    def hypotheses(self):
        return ('clean',) + self.base.faults

    @property
    def weights(self):
        return tuple(4 if k == self.frequent else 1 for k in self.hypotheses)

    @property
    def name(self):
        return self.base.name + '_adaptive_' + self.frequent + '_v1'

    @property
    def family(self):
        return self.base.family

    def spec(self):
        c = self.base
        return f"""Design an adaptive tester. Deliver policy.json.
{c.model.TEXT}

Each device starts fresh. Diagnose exactly one of these hypotheses per device,
in row order: {', '.join(self.hypotheses)}. Their lot counts, respectively,
are {', '.join(map(str, self.weights))}. Use ONE deterministic policy on every
device independently. Do not use results from other devices.
After a whole instruction, observe all its read bits. Decide whether to
stop or which instruction to issue next using only the read history so far.
An instruction with no reads supplies no information. Devices with identical
histories must take the same action, including the first instruction.
Stop only when the diagnosis is unique and the controller permits termination.
A stopped path cannot be extended to distinguish another hypothesis.

Submit a JSON array with one nonempty array of instruction strings per row.
Row i lists all instructions executed on hypothesis i through its stop.
Do not include labels, counts or observed bits. Use only {', '.join(c.model.OPS)}.
Maximum {c.limit} instructions per row and 2048 ASCII bytes per file.
Minimize total instructions over the lot (sum of row length times row count).
A valid but nonoptimal tester fails. There is no other tie breaker.
"""

    def source(self, origin):
        require(origin in STARTS, 'Unsupported origin')
        if origin == 'blank':
            return design.encode([])
        path = search.shortest(self.base.model, self.base.pairs)[0]
        return design.encode([path] * len(self.hypotheses))

    def optima(self):
        costs = {k: total(self.weights, k) for k in frontier(self.base)}
        low = min(costs.values())
        return low, tuple(sorted(k for k, v in costs.items() if v == low))

    def parse(self, raw):
        require(0 < len(raw) <= 2048 and raw.isascii(), 'Invalid policy size')
        try:
            table = json.loads(raw.decode('ascii'))
        except RecursionError as e:
            raise ValueError('Invalid policy nesting') from e
        require(type(table) is list and len(table) == len(self.weights), 'Invalid row count')
        for ops in table:
            require(type(ops) is list and 1 <= len(ops) <= self.base.limit and
                    all(type(op) is str and op in self.base.model.OPS for op in ops),
                    'Invalid instructions')
            search.observe(self.base.model, ops)
        return tuple(map(tuple, table))


def pairs():
    """All original isolation tasks. Prefer two distinct fault-heavy lots."""
    from itertools import combinations
    for c in design.objects():
        if c.objective == 'isolate':
            lots = [Lot(c, k) for k in c.faults + ('clean',)]
            for a, b in combinations(lots, 2):
                if set(a.optima()[1]).isdisjoint(b.optima()[1]):
                    yield a, b
                    break
            else:
                yield lots[0], lots[1]


def objects():
    for a, b in pairs():
        if set(a.optima()[1]).isdisjoint(b.optima()[1]):
            yield a
            yield b
