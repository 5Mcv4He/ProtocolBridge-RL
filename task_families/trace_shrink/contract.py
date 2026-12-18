"""The objective ranges over indices of one trace, not the entire command language."""
from dataclasses import dataclass
from functools import cached_property
from itertools import combinations
import json
from task_families.lin_sequence import catalog, model
from research.phase_ii.audit import require, fingerprint

PAIRS = ((0,1),(0,2),(1,2))


def split(case,seq):
    first = [None]*3
    for tick,(_,out) in enumerate(model.trace(case.devices,seq),1):
        for i,(a,b) in enumerate(PAIRS):
            if first[i] is None and out[a]!=out[b]:
                first[i] = tick
    return tuple(first)


@dataclass(frozen=True)
class Contract:
    case: catalog.EventCase
    raw: str

    @property
    def name(self):
        return self.case.name+'_delete_'+fingerprint(self.raw)[:12]

    @cached_property
    def commands(self):
        seq = self.case.parse(self.raw.encode())
        require(seq and all(split(self.case,seq)),'Not a separating parent')
        return tuple(seq)

    def start(self):
        return json.dumps(list(range(1,len(self.commands)+1)))+'\n'

    def parse(self,raw):
        if not raw.isascii() or len(raw)>256:
            return None
        try:
            idx = json.loads(raw)
        except ValueError:
            return None
        if (type(idx) is list and 0<len(idx)<=len(self.commands)
                and all(type(i) is int and 1<=i<=len(self.commands) for i in idx)
                and idx==sorted(set(idx))):
            return tuple(idx)

    def sequence(self,idx):
        return tuple(self.commands[i-1] for i in idx)

    @cached_property
    def domain(self):
        idx = range(1,len(self.commands)+1)
        return {keep:split(self.case,self.sequence(keep))
                for n in idx for keep in combinations(idx,n)}

    @cached_property
    def minimum(self):
        n = min(len(k) for k,z in self.domain.items() if all(z))
        require(1<n<len(self.commands),'Not a multi-step shrinking task')
        return n

    def result(self,idx):
        if not all(self.domain[idx]):
            return 'collision'
        return 'pass' if len(idx)==self.minimum else 'long'

    def spec(self,known):
        base = self.case.spec().split('The correct implementation follows')[0]
        base = base.replace('# Shortest separating sequence','# Reduce a captured regression test')
        base = base.replace('Design one input sequence','Shorten the given input sequence')
        base = base.replace('among those that achieve this.',
                            'among order-preserving deletions of this capture.')
        lines = '\n'.join(f'{i} {cmd}' for i,cmd in enumerate(self.commands,1))
        limit = (f'A separate length certificate establishes the optimum is {self.minimum} events.\n'
                 if known else '')
        return base+f"""The correct implementation follows the rule above.
Here is the original capture. It separates all three, but is not minimal.
{lines}

Remove events only. Keep the original order. Each remaining event takes
one cycle with no gaps. Recompute all state from the start. Equal command
names at different positions are separate events.
{limit}Edit keep.json to a nonempty JSON array of strictly increasing, one-based
integer positions in the ORIGINAL capture. Maximum 256 ASCII bytes.
Read both files, test your selection and explicitly submit.
"""
