"""Icarus scoring against independent event machines. No terminal feedback to solvers."""
from functools import lru_cache
from itertools import product
import os

from research.phase_vi.assets import pin, require
from research.phase_vii.generalization import whole, pins, handoff as h, handoff_grade as g
from . import tasks, dev


@lru_cache(1024)
def _simulate(panel, obj, text, seed, prefix):
    api = tasks.source(panel)
    if not whole.permitted(text):
        return None
    seq = api._stimulus(obj, seed)
    try:
        return tuple(pins.simulate(whole.ports.strip_comments(text), seq)[0])
    except ValueError as exc:
        if not str(exc).startswith(('Trusted core failed to compile:', 'Incomplete or unknown measurement')):
            raise
        good = next(x['good'] for x in api.systems() if x['obj'] == obj and not x['version'])
        require(tuple(pins.simulate(good, seq)[0]) == tuple(api._truth(obj, 0, seed)), 'Infrastructure')
        return None


def mismatches(panel, t, text):
    api = tasks.source(panel)
    errors = set()
    for j, seed in enumerate(api._SEEDS):
        trace = _simulate(panel, t['obj'], text, seed, os.environ.get('IV'))
        if trace is None:
            return None
        truth = api._truth(t['obj'], t['version'], seed)
        errors.update((j,i) for i, (a, b) in enumerate(zip(trace, truth, strict=True)) if a != b)
    return errors


def qualify(panel):
    api = tasks.source(panel)
    out = []
    for t in api.systems():
        alt = [f'assign {n} = ((({s}) && ({a})) || (!({s}) && ({b})));'
               for n, (s,a,b) in zip(t['names'], t['rules'])]
        target = [f'assign {n} = {dev.mux(rule)};' for n, rule in zip(t['names'], t['rules'])]
        other = next(u for u in api.systems() if u['obj'] == t['obj'] and u['version'] != t['version'])
        fault = [f'assign {n} = {expr};' for n,expr in zip(t['names'], t['errors'])]
        bank = [target, fault, h.lines(other['good'], t['names'])]
        variants = [(str(i)+str(j), [bank[i][0],bank[j][1]]) for i,j in product(range(3),repeat=2)]
        variants += [('other_form', alt), ('provided', h.lines(t['good'], t['names']))]
        for key, lines in variants:
            text = h.merge(t['good'], t['names'], lines)
            e = mismatches(panel, t, text)
            require(e is not None and (not e if key in ('00','other_form','provided')
                    else len(set(j for j, i in e)) == len(api._SEEDS)), f"Weak check {t['obj']} {key}")
            out.append(dict(obj=t['obj'], version=t['version'], case=key, sha=pin(text), errors=len(e)))
    return out


def assess(panel, t, text, mode):
    clean = g.unwrap(text)
    candidate = g.revision(t, clean, mode)
    row = dict(id=t['id'], answer=pin(text), starter=pin(t['draft']), fenced=clean != text.strip(),
               scope=g.scope(t, clean, mode), category='format', passed=False, strict=False)
    if not candidate:
        return row
    row.update(candidate=pin(candidate), category='unmeasured', copy=candidate == t['draft'])
    after = mismatches(panel, t, candidate)
    if after is None:
        return row
    before = mismatches(panel, t, t['draft'])
    require(before is not None and bool(before) == bool(t['mask']), 'Invalid starting point')
    row.update(category='mismatch' if after else 'pass', passed=not after,
               strict=row['scope'] and not row['fenced'] and not after,
               original=len(before), errors=len(after), first_removed=bool(before) and min(before) not in after,
               retained=len(before & after), removed=len(before-after), regressed=len(after-before),
               evidence=pin(str(sorted(after))))
    if mode != 'full':
        gates = h.lines(candidate, t['names'])
        row['isolated'] = []
        for name, gate in zip(t['names'], gates, strict=True):
            single = h.merge(t['good'], [name], [gate])
            row['isolated'].append(mismatches(panel, t, single) == set())
    return row


def grade(panel, mode, answers):
    trials = []
    for t, ans in zip(tasks.cases(panel), answers, strict=True):
        require(t['id'] == ans['id'], 'Wrong order or missing answer')
        trials.append(assess(panel, t, ans['text'], mode))
    return dict(rows=trials)


if __name__ == '__main__':
    from pathlib import Path
    import sys
    from research.phase_vi.pipeline import read, write
    from .study import ALL
    root = Path(sys.argv[1])
    for study in sys.argv[2:]:
        info = ALL[study]
        for arm in info.arms:
            path = root/(study+'-'+arm)
            receipt = read(path/'guard.json')
            require(not receipt['guard_stop'] and not receipt['exit_code'], 'Interrupted attempt')
            answers = read(path/'result.json')['rows']
            if info.panel == 'field':
                from . import field
                result = field.grade(answers)
            else:
                result = grade(info.panel, info.mode, answers)
            write(path/'grade.json', result)
            rows = result['rows']
            if info.panel == 'field':
                print(path.name, len(rows), sum(r['strict'] for r in rows), flush=True)
                continue
            print(path.name, len(rows), sum(r['strict'] for r in rows),
                  [sum(r['passed'] for r in rows if int(r['id'].split('/')[2]) == i)
                   for i in range(4)], sum('errors' in r for r in rows), flush=True)
