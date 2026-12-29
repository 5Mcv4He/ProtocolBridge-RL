"""Track program behavior relative to the same draft and independent pin oracle."""
from collections import Counter, defaultdict

from research.phase_vi.assets import pin, require
from . import handoff_grade as g, handoff as h, handoff_plan as p
from . import handoff_sources as src, handoff_replica as fresh


def changes(before, after):
    return dict(before=len(before), after=len(after), removed=len(before-after),
                regressed=len(after-before), retained=len(before & after),
                first_removed=bool(before) and min(before) not in after)


def failures(sim, obj, version, text):
    for j, seed in enumerate(sim._SEEDS):
        actual = sim._trace(obj, text, seed)
        expected = sim._truth(obj, version, seed)
        for i, (a, b) in enumerate(zip(actual, expected, strict=True)):
            if a != b:
                yield j, i


def audit(study, job):
    panel, mode, _ = p.STUDIES[study]
    sim = fresh if panel == 'replica' else src
    require(panel != 'historical', 'No matched pin map here')
    for t, answer, score in zip(h.tasks(panel), job['result']['rows'], job['grade']['rows'], strict=True):
        require(t['id'] == answer['id'] == score['id'], 'Unmatched delta')
        row = dict(run=job['run'], id=t['id'], source=score.get('module'))
        if score.get('errors') is not None:
            text = g.revision(t, g.unwrap(answer['text']), mode)
            require(pin(text) == score['module'], 'Different revision')
            obj, version = t['obj'], t['version']
            before = set(failures(sim, obj, version, t['draft']))
            after = set(failures(sim, obj, version, text))
            require(len(after) == sum(score['errors']) and bool(before) == bool(t['mask']), 'Event drift')
            row.update(changes(before, after), trace=pin(str(sorted(after))))
        yield row


def summary(rows):
    by = defaultdict(Counter)
    for r in rows:
        b = by[r['run'].split('-')[0]]
        b.update(n=1)
        if 'before' not in r:
            b.update(unmeasured=1)
            continue
        b.update(measured=1, clean=int(not r['before']), damaged=bool(r['before']),
                 regressed=r['regressed'] > 0, final=r['after'] == 0,
                 clean_broken=not r['before'] and bool(r['after']),
                 repaired=r['before'] > 0 and not r['after'],
                 first_removed=r['first_removed'], first_only=r['first_removed'] and r['after'] > 0,
                 tradeoff=r['first_removed'] and r['regressed'] > 0)
    return dict(by)
