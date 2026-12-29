"""A frozen, two-location repair task. No answer keys in the editing API."""
from collections import Counter
from functools import lru_cache
from random import Random
import re
import os

from research.phase_vi.assets import pin, require
from . import curriculum, systems
from .judge import allowed


def lines(text, names):
    result = []
    for name in names:
        statements = re.findall(r'(?m)^assign\s+' + re.escape(name) + r'\s*=[^;]*;', text)
        require(len(statements) == 1, 'Expected one assignment per gate')
        result.append(statements[0])
    return result


def merge(src, names, replacements):
    for old, new in zip(lines(src, names), replacements, strict=True):
        src = src.replace(old, new, 1)
    return src


def edit(src, names, answer):
    """Require exactly two unique named statements. Lock the surrounding module."""
    parts = answer.strip().split(';')
    if len(parts) != 3 or parts[-1] or len(set(names)) != 2:
        return None
    new = {}
    for stmt in parts[:2]:
        line = stmt.strip() + ';'
        m = re.match(r'assign\s+(\w+)\s*=', line)
        if not m or m[1] not in names or m[1] in new or not allowed(line, m[1], src):
            return None
        new[m[1]] = line
    return merge(src, names, [new[name] for name in names])


def request(draft, names, clauses, reverse, mode='edit'):
    context = '\n'.join(lines(draft, names)) if mode == 'edit' else draft
    rules = [f'{name}: {clause}' for name, clause in zip(names, clauses, strict=True)]
    end = ('Return only two Verilog assign statements, in order: ' + ', '.join(names) + '.'
           if mode != 'full' else 'Return the entire module. Keep all other code unchanged.')
    return (context + '\n' + '\n'.join(rules[::-1] if reverse else rules) +
            '\nCheck both assignments. Either, both or neither may be wrong. ' + end)


def training():
    """The same 64 answer texts. Preserve all four damage states in each block."""
    data = curriculum.training(48)['last']
    rng = Random(6108)
    arms = {k: [] for k in ('unique', 'shared')}
    for i in range(16):
        pair = [i, i + 19]
        labels = [rng.randrange(4), rng.randrange(4)]
        salt = rng.randrange(4)
        for j in range(4):
            def item(k, variant):
                return data[4 * pair[k] + (labels[k] ^ (((variant >> k) & 1) << (i % 2)))]
            answer = [item(k, j)['answer'] for k in range(2)]
            names = [s.split()[1] for s in answer]
            clauses = [item(k, j)['prompt'].splitlines()[1] for k in range(2)]
            for arm, rows in arms.items():
                noisy = salt if arm == 'shared' else salt ^ [0, 2, 3, 1][j]
                before = [item(k, noisy)['answer'] for k in range(2)]
                draft = '\n'.join(before)
                rows.append(dict(group=i, mask=noisy ^ j, starter=pin(draft),
                                 prompt=request(draft, names, clauses, bool(i & 2)), answer='\n'.join(answer)))
    for arm, rows in arms.items():
        require(len(set(r['prompt'] for r in rows)) == 64, 'Duplicate input')
        require(len(set(r['starter'] for r in rows)) == (64 if arm == 'unique' else 16), 'Bad pairing')
        for i in range(16):
            require(sorted(r['mask'] for r in rows if r['group'] == i) == list(range(4)), 'Fault skew')
        require([r['answer'] for r in rows] == [r['answer'] for r in arms['unique']], 'Label drift')
    return arms


@lru_cache(None)
def historical():
    by = {}
    for idx, (group, c, grade, legal) in enumerate(systems.targets()):
        sites = systems.TARGETS[c.family]
        source = c.source(legal[0]).strip()
        names = [s[0] for s in sites]
        errors = []
        for j, name in enumerate(names):
            word = sites[j][1 + ((idx + j) % 2)]
            errors.append(systems.invert(systems.statement(source, name), word).split(' = ', 1)[1][:-1])
        by[c.family] = (dict(obj=c.family, version=0, good=source, names=names, errors=errors,
                             clauses=[s[-1] for s in sites]), grade)
    return by


def objects(panel):
    if panel == 'historical':
        return [v[0] for v in historical().values()]
    if panel == 'replica':
        from .handoff_replica import systems as fresh
        return fresh()
    if panel == 'camouflage':
        from .handoff_camouflage import systems as masked
        return masked()
    require(panel == 'blind', 'Unknown panel')
    from .handoff_sources import systems as independent
    return independent()


def tasks(panel):
    for obj in objects(panel):
        names = obj['names']
        clean = lines(obj['good'], names)
        for mask in range(4):
            if panel == 'camouflage' and not mask:
                continue  # exact same clean prompt, reuse the original
            stmts = [f'assign {name} = {obj["errors"][j]};' if mask & (1 << j) else clean[j]
                     for j, name in enumerate(names)]
            draft = merge(obj['good'], names, stmts)
            for reverse in (0, 1):
                yield dict(id=f'{obj["obj"]}/{obj["version"]}/{mask}/{reverse}', obj=obj['obj'],
                           version=obj['version'], names=names, draft=draft, clauses=obj['clauses'],
                           mask=mask, reverse=reverse)


def inputs(panel, mode='edit'):
    require(mode in ('edit', 'context', 'full'), 'Unknown action')
    rows = [dict(id=t['id'], prompt=request(t['draft'], t['names'], t['clauses'], t['reverse'], mode),
                 starter=pin(t['draft'])) for t in tasks(panel)]
    require(len({t['prompt'] for t in rows}) == len(rows), 'Duplicate task prompt')
    require(not {t['prompt'] for t in rows}.intersection(r['prompt'] for arm in training().values()
                                                        for r in arm), 'Training overlap')
    return dict(test=rows)


def verify(panel, obj, version, src):
    return _verified(panel, obj, version, src, os.environ.get("IV"))


@lru_cache(2048)
def _verified(panel, obj, version, src, _simulator):
    if panel == 'historical':
        g = historical()[obj][1]
        checks = [systems.check(g, src, role) for role in ('terminal', 'heldout')]
        scores = [c['reward'] for c in checks]
        if None in scores:
            require(all(t['category'] == 'invalid_submission' for t in checks), 'Unresolved simulation')
            return dict(category='invalid', scores=scores)
        return dict(category='pass' if all(scores) else '/'.join(c['category'] for c in checks), scores=scores)
    if panel == 'replica':
        from .handoff_replica import check
    else:
        from .handoff_sources import check
    return check(obj, version, src)


def controls(panel):
    out = []
    for t in tasks(panel):
        if t['reverse']:
            continue
        verdict = verify(panel, t['obj'], t['version'], t['draft'])
        passed = verdict['category'] == 'pass'
        require(passed == (not t['mask']), 'Unobservable or invalid mutant ' + t['id'])
        if not passed:
            if panel == 'historical':
                require(verdict['category'] == 'transition_mismatch/transition_mismatch', t['id'])
            else:
                require(verdict['category'] == 'mismatch' and all(verdict['errors']), t['id'])
        out.append(dict(id=t['id'], source=pin(t['draft']), **verdict))
    return out
