"""Repair or retain real Handoff submissions. Exploratory reuse, never a fresh split.

Only questions() goes to the solver. audit() retains both sides of every parent
contrast, including labels. The denominator is a unique contract and module,
not a pair, prompt ordering, run or independent source.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from functools import lru_cache
from subprocess import SubprocessError

from research.phase_vi.assets import pin, require
from research.phase_vii.generalization import handoff as h, handoff_grade as g
from . import recycle

VERSION = 'historical-patch-v1'


@lru_cache(None)
def _cases():
    originals = {(p, t['obj'], t['version']): t
                 for p in ('historical', 'replica', 'blind')
                 for t in h.tasks(p) if not t['mask'] and not t['reverse']}
    rows = {}
    for job in recycle.jobs():
        c = job['contract']
        panel, obj, version = c['panel'], c['obj'], c['version']
        spec = originals[panel, obj, version]
        for index, role in enumerate(('good', 'bad')):
            sha = c[role]
            draft = job['sources'][sha]
            require(pin(draft) == sha, 'Starter changed')
            key = (obj, version, sha)
            if key not in rows:
                names = spec['names']
                prompt = h.request(draft, names, spec['clauses'], False, 'context')
                prompt += ' Write one statement per line.'
                rows[key] = dict(id=pin(VERSION + prompt), prompt=prompt, starter=sha,
                                 panel=panel, obj=obj, version=version, names=names,
                                 draft=draft, role=role, parents=[])
            row = rows[key]
            require(row['role'] == role and row['panel'] == panel, 'Conflicting starter history')
            for parent in job['parents']:
                require(parent['receipts'][index][2] == sha, 'Unlinked parent')
                row['parents'].append(dict(pair=job['id'], **parent))
    require(len({t['id'] for t in rows.values()}) == len(rows) > 0, 'Duplicate or absent prompt')
    return tuple(sorted(rows.values(), key=lambda t: t['id']))


def questions():
    return dict(test=[dict(id=t['id'], prompt=t['prompt'], starter=t['starter']) for t in _cases()])


def audit():
    rows = [dict(id=t['id'], prompt=pin(t['prompt']), starter=t['starter'], panel=t['panel'],
                 obj=t['obj'], version=t['version'], role=t['role'], parents=deepcopy(t['parents']))
            for t in _cases()]
    parents = [p for r in rows for p in r['parents']]
    return dict(version=VERSION, use='exploratory_reuse', cases=len(rows),
                starters=len({r['starter'] for r in rows}), roles=Counter(r['role'] for r in rows),
                objects=len({r['obj'] for r in rows}), contracts=len({(r['obj'], r['version']) for r in rows}),
                pairs=len({p['pair'] for p in parents}), questions=len({p['question'] for p in parents}),
                rows=rows)


def _verdict(t, src):
    """A confirmed pass needs both original grids or both original traces."""
    try:
        result = h.verify(t['panel'], t['obj'], t['version'], src)
    except (OSError, SubprocessError):
        return dict(category='environment')
    except KeyError as exc:
        if exc.args != ('IV',):
            raise
        return dict(category='environment')
    except ValueError as exc:
        if str(exc).startswith(('Simulator failed known-good', 'Provide the Icarus prefix',
                                'Trusted core failed to compile:', 'Incomplete or unknown measurement')):
            return dict(category='environment')
        if str(exc) in ('Unresolved simulation', 'Inconclusive simulation'):
            return dict(category='unknown')
        raise
    category = result['category']
    if category in ('invalid', 'compile', 'environment', 'unknown'):
        return dict(category=category)
    key = 'scores' if t['panel'] == 'historical' else 'errors'
    if key == 'scores' and 'compile_error' in category:
        return dict(category='compile')
    values = result.get(key)
    if not values or len(values) != 2 or not all(type(v) is int and v >= 0 for v in values):
        return dict(category='unknown')
    if key == 'scores':
        require(max(values) <= 1, 'Invalid binary score')
        passed = all(values)
    else:
        passed = not any(values)
    require(passed == (category == 'pass'), 'Inconsistent terminal verdict')
    return dict(category=category, **{key: values})


def _assess(t, text):
    clean = g.unwrap(text)
    candidate = g.revision(t, clean, 'context')
    ordered = g.scope(t, clean, 'context')
    lines = clean.splitlines()
    scope = ordered and len(lines) == 2 and all(line.rstrip().endswith(';') for line in lines)
    row = dict(id=t['id'], answer=pin(text), starter=t['starter'], fenced=text.strip() != clean,
               scope=scope, category='format',
               strict=False, passed=False, reward=0, measured=False)
    if candidate is None:
        return row
    result = _verdict(t, candidate)
    passed = result['category'] == 'pass'
    strict = passed and row['scope'] and not row['fenced']
    unresolved = result['category'] in ('unknown', 'environment')
    row.update(candidate=pin(candidate), copy=candidate == t['draft'], passed=passed,
               strict=strict, reward=None if unresolved else int(strict),
               measured='scores' in result or 'errors' in result, **result)
    return row


def grade(answers):
    """Strict delivery includes format. An unavailable verdict has no reward."""
    pairs = list(zip(_cases(), answers, strict=True))
    require(all(t['id'] == a['id'] and isinstance(a['text'], str) for t, a in pairs),
            'Wrong order or missing answer')
    return dict(rows=[_assess(t, a['text']) for t, a in pairs])


def summarize(jobs):
    """Counts across trials, with separate denominators for repair and retention."""
    total, categories = Counter(), Counter()
    panels, objects = defaultdict(Counter), defaultdict(Counter)
    for job in jobs:
        for t, r in zip(_cases(), job['grade']['rows'], strict=True):
            require(t['id'] == r['id'] and t['starter'] == r['starter'], 'Wrong grade identity')
            bad = t['role'] == 'bad'
            categories[r['category']] += 1
            for counts in (total, panels[t['panel']], objects[t['obj']]):
                counts.update(n=1, strict=r['strict'], passed=r['passed'], measured=r['measured'],
                              unknown=r['category'] == 'unknown', environment=r['category'] == 'environment',
                              damaged=bad, fixed=bad and r['strict'], clean=not bad,
                              preserved=not bad and r['strict'],
                              functional_fixed=bad and r['passed'],
                              functional_preserved=not bad and r['passed'],
                              regressed=not bad and r['measured'] and not r['passed'])
    return dict(total=total, panels=dict(panels), objects=dict(objects), categories=categories)
