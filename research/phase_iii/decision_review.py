"""Decompose repair into correction and preservation on an entire input cube."""
from collections import Counter
import json
from . import logic_study as study
from .exchange import require,v

ROOT = study.pair.receiver.ROOT


def verify(d):
    row = study.observe(d)
    c = study.pair.cells.generate.Cell(row['kind'])
    name = d['task']['deliverable']
    def errors(src):
        return study.wrong(c,row['arm'],src)
    src = d['initial'][name]
    before = errors(src)
    require(before is not None and before,'No defect')
    first = None
    changes = 0
    back = set()
    retested = set()
    for e in d['trace']:
        if not e['executed']:
            continue
        a = e['action']
        if a['tool']=='edit':
            if src!=a['content']:
                changes += 1
            src = a['content']
        if a['tool']!='test':
            continue
        after = errors(src)
        if first is None:
            first = 'invalid' if after is None else 'wrong' if after else 'pass'
        if after is not None:
            retested.add(src)
            back.update(after-before)
    outcome = 'missing'
    if row['submitted']:
        final = errors(src)
        if final is None:
            outcome = 'invalid'
        elif not final:
            outcome = 'pass'
        elif not (final & before):
            outcome = 'exchanged'
        elif final-before:
            outcome = 'mixed'
        else:
            outcome = 'residual'
    return dict(row,changes=changes,first_test=first,outcome=outcome,
                introduced_at_test=len(back),tested_valid=bool(row['submitted'] and src in retested),
                initially_correct=2**len(c.pins)-len(before),initial_set=sorted(before))


def profile(root=ROOT/'logic-study'):
    rows = list(study.audit(root))
    detailed = {z['trial']:verify(v.read(root/(z['trial']+'.json'))) for z in rows}
    # Multiple blocks for the same start are clustered by engineering object.
    cube = {}
    for r in detailed.values():
        key = r['kind'],r['origin']
        require(cube.setdefault(key,r['initial_set'])==r['initial_set'],'Different initial errors')
    m = study.compare(rows)
    for a in 'NS':
        g = [z for z in detailed.values() if z['arm']==a]
        m[a].update(outcome=Counter(r['outcome'] for r in g),
                    first_test=Counter(r['first_test'] for r in g),
                    parents_solved=len({(r['kind'],r['origin']) for r in g if r['success']}),
                    both_blocks=sum(n==2 for n in Counter((r['kind'],r['origin'])
                                     for r in g if r['success']).values()),
                    edits=sum(r['changes'] for r in g),
                    collateral_at_test=sum(bool(r['introduced_at_test']) for r in g))
    m['remove_one_object'] = {k:sum(m['kind'].values())-n for k,n in m['kind'].items()}
    return m


if __name__=='__main__':
    print(json.dumps(profile(),indent=2))
