"""Measure literal and semantic overlap rather than counting renamed gates."""
from collections import Counter
from itertools import permutations
from functools import lru_cache
from pathlib import Path
import re

from research.phase_vi.assets import require, pin
from research.phase_vii.archive import digest
from research.phase_vii.generalization.review import signature
from . import oracle, tasks


def identity():
    base = Path(__file__).parent
    panels = ['dev', 'reserve']
    return dict(panels={p:signature(tasks.cases(p)) for p in panels},
                sources={p:digest(base/(p+'.py')) for p in panels})


@lru_cache(None)
def canonical(rule):
    """All permutations of the four inputs. Never negate, complement or swap output."""
    names = sorted(set(re.findall(oracle.IDENT, ' '.join(rule))))
    require(len(names) == 4, 'Expected four symbolic arguments')
    return min(''.join(map(str, oracle.expected(order,rule))) for order in permutations(names))


def audit():
    training = tasks.training()['unique']
    trained = [canonical(oracle.rule(line)[1]) for r in training
               for line in r['prompt'].splitlines()[2:4]]
    out = {'training': Counter(trained)}
    seen = set()
    for p in ['dev','reserve','exotic']:
        contracts = tasks.source(p).systems()
        modules = {pin(r['good']) for r in contracts}
        require(not (seen & modules) and len(contracts) == len(modules), 'Duplicate modules')
        seen.update(modules)
        values = {r['obj']+'/'+str(r['version']):[canonical(tuple(x)) for x in r['rules']]
                  for r in contracts}
        all_gates = [x for pair in values.values() for x in pair]
        out[p] = dict(gates=len(all_gates), objects=len({r['obj'] for r in contracts}),
                      templates=len(set(all_gates)), observed=sum(v in trained for v in all_gates),
                      contracts=values)
    return out


def extension():
    return dict(panel=signature(tasks.cases('exotic')),
                source=digest(Path(__file__).with_name('exotic.py')))


def protocol():
    from .study import STUDIES, material
    blocks = {}
    for k, info in STUDIES.items():
        train, test = material(k)
        blocks[k] = dict(panel=info.panel, train=info.train, arms=list(info.arms),
                         input=signature(train), test=signature(test),
                         n=len(test['test'])*len(info.arms))
    return dict(initial=identity(), extension=extension(), blocks=blocks)
