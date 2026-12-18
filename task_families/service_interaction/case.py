"""Cross sampled enable with state management and predict the three fault signatures."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json
from task_families.sampled_service import contract as cat
from research.phase_ii.audit import require


def outcome(c,bits):
    *front,launch,slow,late = bits
    fast,slow_line = crossings()
    sample = launch and (fast,slow_line)[slow]<(2+late)*10000
    def value(variant,high):
        values = front.copy()
        if not high:
            values[c.inputs.index('selected')] = 0
        return cat.service.Contract(c.kind,variant).expected(values)
    return (value(c.variant,sample),value(c.variant,launch),
            value(1-c.variant,sample),value(1-c.variant,launch))


@lru_cache(maxsize=1)
def crossings():
    return cat.verify.timing()


def signature(outputs):
    return ''.join(str(int(z!=outputs[0])) for z in outputs[1:])


@lru_cache(maxsize=6)
def classes(c):
    out = {}
    for word in product((0,1),repeat=10):
        bits = (0,)+word
        sig = signature(outcome(c,bits))
        out.setdefault(sig,[]).append(bits)
    return out


@dataclass(frozen=True)
class Case:
    c: cat.Contract
    goal: str

    @property
    def name(self):
        return f'{self.c.name}_signature_{self.goal}'

    def spec(self):
        c = self.c
        common = c.spec().split('Repair policy.sv, a fragment inserted inside a fixed controller. The\n')[1]
        common = common.split('Deliver exactly')[0]
        alt = cat.service.PROFILES[c.kind][3][1-c.variant]
        return f"""# Expose a fault signature at the {c.kind} boundary

The {common}
Three implemented variants of this reference are available:
T samples the local enable as launch, ignoring line delay.
P changes only the service rule to this alternate behavior:
{alt}
B makes BOTH changes. Everything else, including reset, remains the same.

Choose a single input where the mismatch flags for T, P and B, in that
order, are exactly {self.goal}. A flag is 1 if ANY of that variant's three
outputs differs from the reference on that same input, and 0 otherwise.

Deliver witness.json as one JSON array of input names to set HIGH without
duplicates. Unlisted inputs are zero. Do not list reset. Maximum 256 ASCII
bytes. Read both files, edit the array, test and submit explicitly.
"""

    def parse(self,raw):
        if not raw.isascii() or len(raw)>256:
            return None
        try:
            on = json.loads(raw)
        except ValueError:
            return None
        pins = self.c.inputs
        if (type(on)!=list or any(type(k)!=str or k not in pins[1:] for k in on)
                or len(on)!=len(set(on))):
            return None
        return tuple(int(k in on) for k in pins)

    def encode(self,bits):
        return json.dumps([k for k,x in zip(self.c.inputs,bits,strict=True) if x])+'\n'


def cases():
    for c in cat.family():
        bank = classes(c)
        rare = set(bank)-{'000','101','011'}
        require(len(rare)==1 and rare<={'001','100'} and len(bank)==4,'Changed interaction')
        for k in ('101','011',rare.pop()):
            yield Case(c,k)
