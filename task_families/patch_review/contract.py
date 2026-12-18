from dataclasses import dataclass
from functools import cached_property
import json
from research.phase_ii.audit import require


@dataclass(frozen=True)
class Review:
    parent: str
    profile: str
    kind: str
    variant: int | None
    pins: tuple
    rule: str
    prior: str
    revised: str
    old: frozenset
    new: frozenset

    @property
    def name(self):
        return 'review_'+self.parent.replace('-','_')

    @property
    def target(self):
        return min(self.old)

    @property
    def width(self):
        return len(self.pins)

    def label(self,value):
        return f'{value:0{self.width}b}'

    @cached_property
    def changes(self):
        require(self.target not in self.new and self.new-self.old,'No observable tradeoff')
        return {x:(x^self.target).bit_count() for x in sorted(self.new-self.old)}

    @property
    def minimum(self):
        return min(self.changes.values())

    def result(self,x):
        if x in self.old:
            return 'prior_wrong'
        if x not in self.new:
            return 'revised_ok'
        return 'pass' if self.changes[x]==self.minimum else 'far'

    def encode(self,x):
        return json.dumps([n for n,b in zip(self.pins,self.label(x),strict=True) if b=='1'])+'\n'

    def parse(self,raw):
        if len(raw)>256 or not raw.isascii():
            return None
        try:
            pins = json.loads(raw)
        except ValueError:
            return None
        if (type(pins) is list and all(type(k) is str and k in self.pins for k in pins)
                and len(set(pins))==len(pins)):
            return int(''.join('1' if k in pins else '0' for k in self.pins),2)

    def spec(self,disclose):
        hint = (f'The minimum is known to be {self.minimum} input bit flips.\n'
                if disclose else '')
        return f"""# Find the nearest regression

{self.rule}

Two versions of the logic follow. Read them as independent circuits.
BEFORE
{self.prior}
AFTER
{self.revised}

The initial witness.json specifies an input where BEFORE was wrong and
AFTER is correct. Find a different input where BEFORE satisfies ALL output
requirements and AFTER violates at least one. Minimize the number of input
bits changed relative to that initial input. Any minimum is accepted.
{hint}
Return one JSON array of the names of all HIGH inputs (not the changed
inputs). All others are zero. Order does not matter. No duplicates, use
only these pin names: {' '.join(self.pins)}. Maximum 256 ASCII bytes.
Read both files, edit witness.json, test and explicitly submit.
"""
