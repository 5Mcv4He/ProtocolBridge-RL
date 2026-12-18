import json
"""Trusted reference terms and single-rule challenge families for the receiver."""
from .generate import RULES, Cell, fingerprint, require
from .verify import judge, parse

# First set of terms depends on the sampled event. The rest do not.
TERMS = {
    'irq_set': (['--1'], ['10-']),
    'irq_clear': (['-0-'], ['10-']),
    'drop': (['100'], []),
    'spill': (['1---'], ['--10']),
    'rise': (['010'], []),
    'filter': (['1-0','-10'], ['110']),
}
WRONG = {
    'irq_set': (['-01'], ['10-']),      # clear defeats a concurrent set
    'irq_clear': (['-00'], ['10-']),    # an output mask also discards an arrival
    'drop': (['1-0'], []),              # no reuse during drain
    'spill': (['10--'], ['--10']),      # reuse during drain
    'rise': (['-10'], []),              # level instead of transition
    'filter': (['1-0','-10'], []),      # ignores a majority in the two past samples
}


def examples(cell):
    for name, windows, rule, reset in (
        ('reference', ['10-', '1-1'], TERMS, '0'),
        ('disjoint', ['10-', '111'], TERMS, '0'),
        ('ignore_settling', ['1--'], TERMS, '0'),
        ('priority_or_state', ['10-', '1-1'], WRONG, '0'),
        ('ignore_reset', ['10-', '1-1'], TERMS, '-'),
    ):
        hot, extra = rule[cell.kind]
        lines = [p+reset+s for p in windows for s in hot]+['---'+reset+s for s in extra]
        yield name, (json.dumps(lines)+'\n').encode()
    yield 'constant_high', (json.dumps(['-'*len(cell.pins)])+'\n').encode()


def qualify(cell, prefix=None):
    for name, raw in examples(cell):
        require(parse(cell,raw), 'Malformed control')
        for role in ('public','terminal'):
            z = judge(cell,raw,role,prefix)
            require(z['reward']==int(name in ('reference','disjoint')), 'Unexpected outcome')
            if not z['reward']:
                i = z['observation']['index']
                bits = list(cell.rows())[i if role=='public' else -1-i]
                require(cell.truth(bits)==int(z['observation']['expected']), 'Wrong cause')
                if name=='ignore_settling':
                    require(bits[:4]==(1,1,0,0),'Not a slow early sample')
                if name=='ignore_reset':
                    require(bits[3]==1, 'Not a reset failure')
            yield dict(task=cell.name, control=name, source=fingerprint(raw.decode()), role=role, **z)
