"""Compile production test objectives into bounded, specification-sensitive tasks."""
from dataclasses import dataclass
from functools import cached_property
import json

from research.phase_ii.audit import require
from . import memory,retention,search

STARTS = ('blank','diagnose')
# Physical fault identifiers, never part of the stimulus file or file name.
TARGETS = {
    memory: {
        'detect': ('124','126','12345','12356','123456'),
        'isolate': ('124','126','12345','12356','123456')},
    retention: {
        'detect': ('123','125','12345'),
        'isolate': ('15','23','24','25','234','235','12345')},
}


def encode(program):
    return json.dumps(program,separators=(',',':'))+'\n'


@dataclass(frozen=True)
class Contract:
    model: object
    objective: str
    faults: tuple

    def __post_init__(self):
        require(self.model in TARGETS and self.objective in ('detect','isolate') and
                len(self.faults)>=2 and len(set(self.faults))==len(self.faults) and
                set(self.faults)<=set(self.model.FAULTS[1:]),'Invalid hypotheses')

    @property
    def family(self):
        return self.model.NAME

    @property
    def name(self):
        return '_'.join((self.family,self.objective,*self.faults,'v1'))

    @cached_property
    def pairs(self):
        return search.obligations(self.model,self.faults,self.objective=='isolate')

    @property
    def limit(self):
        return len(search.shortest(self.model,self.pairs)[0])

    def spec(self):
        criterion = ('Each listed fault must give a different response from clean.'
                     if self.objective=='detect' else
                     'All responses, including clean, must be pairwise distinct.')
        return f"""Write a shortest production test in stimulus.json.
{self.model.TEXT}

Test the clean device and only these fault hypotheses: {', '.join(self.faults)}.
Use one fixed program, without branching. Compare complete observed bit streams.
{criterion}
Cost counts instructions, not samples. No hidden command alternatives.
Submit one nonempty JSON array of strings from {', '.join(self.model.OPS)}.
All instructions must follow the controller rules. Maximum file size 512 ASCII
bytes, maximum 24 instructions. A legal but nonminimal program fails.
"""

    def source(self,origin):
        require(origin in STARTS,'Unsupported origin')
        if origin=='blank':
            return encode([])
        return encode(['D1','U-','U1'] if self.model is memory else list('TLIPWRU'))


def objects():
    for model,roles in TARGETS.items():
        for goal,sets in roles.items():
            for codes in sets:
                yield Contract(model,goal,tuple(model.FAULTS[int(n)] for n in codes))


def parse(c,raw):
    require(0<len(raw)<=512 and raw.isascii(),'Program length')
    try:
        ops = json.loads(raw.decode('ascii'))
    except RecursionError as exc:
        raise ValueError('Invalid nesting') from exc
    require(type(ops)==list and 1<=len(ops)<=24 and
            all(type(x)==str and x in c.model.OPS for x in ops),'Invalid program')
    return tuple(ops),search.observe(c.model,ops)


def classify(c,ops,samples):
    mask = search.improves(samples,c.pairs)
    return dict(separated=mask.bit_count(),required=len(c.pairs),within_budget=len(ops)<=c.limit)
