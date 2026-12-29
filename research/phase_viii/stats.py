"""Keep behavior, protocol compliance and dependence separate."""
from collections import Counter, defaultdict
from research.phase_vi.assets import require
from research.phase_vii.generalization.review import paired_difference, cost


def inventory(rows):
    stats = Counter()
    seen = set()
    for r in rows:
        obj, version, mask, reverse = r['id'].split('/')
        mask = int(mask)
        stats.update(n=1, strict=r['strict'], functional=r['passed'], fenced=r['fenced'],
                     parsed='candidate' in r, measured='errors' in r,
                     damaged=bool(mask), fixed=bool(mask) and r['strict'], clean=not mask,
                     preserved=not mask and r['strict'],
                     both_faults=mask == 3, fixed_both=mask == 3 and r['strict'],
                     original_order=reverse == '0' and r['strict'],
                     reversed_order=reverse == '1' and r['strict'],
                     first_removed=r.get('first_removed', False),
                     regressed=r.get('regressed', 0) > 0,
                     moved=r.get('first_removed', False) and r['regressed'] > 0,
                     copy_on_damaged=bool(mask) and r.get('copy', False))
        if r['strict']:
            seen.add(r['candidate'])
    stats['distinct_passes'] = len(seen)
    return stats


def summarize(jobs):
    all_rows = []
    by_object = defaultdict(list)
    two, four = defaultdict(list), defaultdict(list)
    signals = Counter()
    crossed = defaultdict(dict)
    for job in jobs:
        ids = [r['id'] for r in job['grade']['rows']]
        require(len(ids) == len(set(ids)) and ids, 'Duplicate or empty job')
        for r in job['grade']['rows']:
            obj, version, mask, order = r['id'].split('/')
            require(order in ('0','1') and version in ('0','1') and mask in ('0','1','2','3'),
                    'Invalid pairing dimensions')
            all_rows.append(r)
            by_object[obj].append(r)
            if mask != '0':
                two[job['run'], obj, version, mask].append(r['strict'])
            if mask == '3':
                four[job['run'], obj].append((r['strict'], r['starter']))
                crossed[job['run'],obj,order][version] = r
            for i, ok in enumerate(r.get('isolated', [])):
                if int(mask) >> i & 1:
                    signals.update(faults=1, repaired=ok)
                else:
                    signals.update(healthy=1, retained=ok)
    require(all(len(x)==2 for x in two.values()) and
            all(len(x)==4 and len(set(y[1] for y in x))==1 for x in four.values()), 'Broken pairing')
    paired = Counter()
    for versions in crossed.values():
        a, b = versions['0'], versions['1']
        measurable = 'errors' in a and 'errors' in b
        same = measurable and a['candidate']==b['candidate']
        require(not (same and a['passed'] and b['passed']), 'Unseparated policies')
        paired.update(pairs=1, both=a['strict'] and b['strict'],
                      only_one=a['strict'] != b['strict'], neither=not a['strict'] and not b['strict'],
                      comparable=measurable, identical=same)
    return dict(total=inventory(all_rows), measured_gates=signals, matched_specs=paired,
                objects={obj: inventory(rows) for obj, rows in by_object.items()},
                both_orders=[sum(map(all, two.values())), len(two)],
                order_sensitive=sum(a != b for a,b in two.values()),
                two_specs_two_orders=[sum(all(x[0] for x in group) for group in four.values()), len(four)],
                cost=cost(jobs))


def contrast(left, right):
    def extract(jobs):
        out = {}
        for job in jobs:
            for r in job['grade']['rows']:
                obj, version, mask, order = r['id'].split('/')
                key = (job['result']['plan']['seed'], r['id'], r['starter'])
                require(key not in out, 'Duplicate seed and task')
                if mask != '0':
                    out[key] = r['strict']
        return out
    a,b = extract(left),extract(right)
    require(a.keys() == b.keys() and bool(a), 'Unmatched conditions')
    return dict(n=len(a), **paired_difference([dict(group=k[1].split('/')[0]) for k in a],
                                             list(a.values()), [b[k] for k in a]))
