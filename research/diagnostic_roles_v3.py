"""Group stimulus objectives by input/observation relations, never by test count."""
from collections import defaultdict
import json

from task_families.diagnostics_v1.objects import controls, LEGAL, predict
from task_families.diagnostics_v3.pool import query, OLD, ROOT, read, require, sha
from task_families.diagnostics_v3.overlap import challenge


def obligations(c):
    if 'depth' in c:
        return ('fifo', c['depth'])
    if 'registers' in c:
        # A bijection between address sets preserves the entire state trajectory.
        # Register index does not participate in any mutant. Wait changes the
        # transactor, but does not change a returned data word after completion.
        regs = tuple(sorted((r['access'],r['reset'],r['write_mask']) for r in c['registers']))
        return ('apb', controls(c), regs)
    # Every aligned request within the window is classified by its size, lane
    # and equality partition over all observed outputs. Repeated occurrences of
    # a partition expose no additional divergence for these stateless faults.
    classes = set()
    for width in c['transfer_bytes']:
        for addr in range(c['base']+(-c['base'])%width, c['base']+c['size']-width+1, width):
            values = [predict(c,[[addr,width]],k) for k in LEGAL+controls(c)]
            require(values[0]==values[1], 'Different correct results')
            classes.add((width,addr%4,tuple(values.index(x) for x in values)))
    require(classes, 'Empty address domain')
    return ('ahb', controls(c), tuple(sorted(classes)))


def categories():
    catalog = list(query())
    original = read(OLD/'objects.json')
    result = defaultdict(list)
    for c in original:
        base = c['task_id']
        items = [r for r in catalog if r['base']==base and r['status']!='declined']
        if not items:
            continue
        key = obligations(c)
        separated = challenge(c)['status']!='same_predicate'
        for item in items:
            goal = item['goal'] if separated else 'detect_or_isolate'
            result[key,goal].append(dict(base=base,goal=item['goal'],status=item['status']))
    groups = [dict(signature=k,goal=g,items=v) for (k,g),v in result.items()]
    return dict(script=sha(__file__),objects=sha(OLD/'objects.json'),
                sources={s:sha(ROOT/s) for s in ('task_families/diagnostics_v1/objects.py',
                         'task_families/diagnostics_v1/oracle.py','task_families/diagnostics_v3/overlap.py')},
                scope='Stimulus scoring obligations modulo address, wait and repeated single-access classes. '
                      'Not equivalence of RTL, solver difficulty or EDA qualification. No evidence inherited.',
                candidates=sum(len(g['items']) for g in groups),groups=groups,
                missing=[j for j,g in enumerate(groups) if not any(x['status']=='qualified' for x in g['items'])])


if __name__=='__main__':
    print(json.dumps(categories(),indent=2))
