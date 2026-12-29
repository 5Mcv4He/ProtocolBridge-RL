"""Choose repairs with a finite public smoke test. No access to terminal verdicts."""
from collections import Counter, defaultdict
from functools import lru_cache
import os
import re

from research.phase_vi.assets import pin, require
from . import handoff as h, handoff_grade as grade, handoff_sources as src, pins, whole

# A separate micro-test, never a slice selected from a candidate's first failure.
PUBLIC = ((1, 0), (0, 0x101), (0, 0x304), (0, 0x702), (0, 0x502), (0, 0xF06),
          (1, 0), (0, 0x207), (0, 0x309), (0, 0x40B), (0, 0x70F))
PAIRS = PUBLIC + tuple(event for a in range(16) for b in range(16)
                       for event in ((1, 0), (0, a*256+35), (0, b*256+93)))
POLICIES = dict(raw=(), guard=('dd',), repair=('aa', 'dd', 'ad', 'da'),
                pair=('aa', 'bb', 'dd', 'ab', 'ba', 'ad', 'da', 'bd', 'db'))


@lru_cache(1024)
def _smoke(text, prefix, extended):
    seq = PAIRS if extended else PUBLIC
    if not whole.permitted(text):
        return None
    try:
        return tuple(pins.simulate(whole.ports.strip_comments(text), seq)[0])
    except ValueError as exc:
        if not str(exc).startswith(('Trusted core failed to compile:', 'Incomplete or unknown measurement')):
            raise
        # Fail closed on a broken simulator, rather than marking the design wrong.
        require(pins.simulate(whole.HEADER+'\nassign y = d;\nendmodule', seq)[0] ==
                [d for _, d in seq], 'Public simulation unavailable')
        return None


def smoke(obj, version, text, extended=False):
    return _smoke(text, os.environ.get('IV'), extended) == tuple(
        src._MODELS[obj](version, PAIRS if extended else PUBLIC))


def patch(draft, names, answer, mode):
    text = grade.unwrap(answer)
    if mode == 'full':
        # Ignore a damaged surrounding module only for the explicitly protected editor.
        lines = []
        for name in names:
            candidates = re.findall(r'\bassign\s+' + re.escape(name) + r'\s*=[^;]+;', text)
            if len(candidates) != 1:
                return None
            lines.extend(candidates)
        text = '\n'.join(lines)
    return h.edit(draft, names, text)


def choose(draft, names, first, other, policy, test):
    """Only the draft, predicted assignments and public pass bit affect selection."""
    candidates = {key: h.lines(text, names) for key, text in
                  [('d', draft), ('a', first), ('b', other)] if text}
    tried = {}
    for key in POLICIES[policy]:
        if any(k not in candidates for k in key):
            continue
        variant = h.merge(draft, names, [candidates[k][j] for j, k in enumerate(key)])
        if variant in tried:
            continue
        tried[variant] = test(variant)
        if tried[variant]:
            return variant, key, len(tried)
    return first, None, len(tried)


def decisions(study, run, extended=False):
    from .handoff_plan import STUDIES
    panel, mode, _ = STUDIES[study]
    require(panel in ('blind', 'camouflage'), 'Public protocol not defined')
    answers = run['result']['rows']
    tasks = list(h.tasks(panel))
    for i, (t, ans) in enumerate(zip(tasks, answers, strict=True)):
        twin = i ^ 1
        require(t['draft'] == tasks[twin]['draft'] and t['reverse'] != tasks[twin]['reverse']
                and ans['id'] == t['id'] and answers[twin]['id'] == tasks[twin]['id'], 'Bad pair')
        obj, version, draft, names = t['obj'], t['version'], t['draft'], t['names']
        first, second = [patch(draft, names, a['text'], mode) for a in (ans, answers[twin])]
        for policy in POLICIES:
            result, key, count = choose(draft, names, first, second, policy,
                                        lambda text: smoke(obj, version, text, extended))
            yield dict(run=run['run'], id=t['id'], policy=policy, picked=key, tests=count,
                       source=pin(result) if result else None), result


def audit(study, run, extended=False):
    # Compute every choice before accessing a hidden score. The reported unit is
    # an ordered query; a second description reuses its paired decode.
    selected = list(decisions(study, run, extended))
    original = {r['id']: r for r in run['grade']['rows']}
    for meta, candidate in selected:
        obj, v, _, _ = meta['id'].split('/')
        ok = bool(candidate and h.verify('blind', obj, int(v), candidate)['category'] == 'pass')
        yield dict(meta, passed=ok, initial=original[meta['id']]['passed'])


def summarize(rows):
    tables, paired = {}, defaultdict(list)
    for row in rows:
        group = row['run'].split('-')[0]
        table = tables.setdefault(group, {}).setdefault(row['policy'], {})
        key, _ = row['id'].rsplit('/', 1)
        paired[group, row['policy'], row['run'], key].append(row['passed'])
        for k in ('all', 'damaged' if int(key.split('/')[-1]) else 'clean'):
            b = table.setdefault(k, Counter())
            b.update(n=1, passed=row['passed'], tests=row['tests'],
                     accepted=row['picked'] is not None,
                     false_accept=row['picked'] is not None and not row['passed'],
                     won=row['passed'] and not row['initial'], lost=not row['passed'] and row['initial'])
    for (group, policy, run, key), pair in paired.items():
        require(len(pair) == 2, 'Missing order')
        b = tables[group][policy]['all']
        b.update(both_orders=all(pair), discordant=pair[0] != pair[1])
    return tables
