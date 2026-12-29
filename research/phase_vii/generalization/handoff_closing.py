"""After observing omitted block terminators, compare equal-length reminders."""
from collections import Counter
from pathlib import Path
import re
import sys

from research.phase_vi.assets import require
from research.phase_vi.pipeline import write
from ..archive import digest, load
from . import handoff as h, handoff_grade as g, handoff_plan as p, review

HINTS = dict(ports='Preserve every signal and port name.',
             blocks='Preserve every begin and end keyword.')


def examples():
    for panel, obj in [('blind', 'arbiter'), ('replica', 'alarm')]:
        for t in h.tasks(panel):
            if t['obj'] == obj:
                yield panel, t


def inputs():
    tests = []
    for panel, t in examples():
        prompt = h.request(t['draft'], t['names'], t['clauses'], t['reverse'], 'full')
        for key, reminder in HINTS.items():
            tests.append(dict(id=t['id']+'/'+key, prompt=prompt+' '+reminder))
    require(len(set(x['prompt'] for x in tests)) == 64, 'Missing comparison')
    return dict(test=tests)


def plan(arm, adapter):
    require(arm in p.SECOND, 'Only the frozen whole-file fits')
    cfg = p.plan('full', arm)
    del cfg['files'][cfg['test']]
    cfg.update(arm='base', start='full-'+arm, test='closing-test.json', adapter=adapter)
    cfg['files'][cfg['test']] = review.signature(inputs())
    return cfg


def prepare(root):
    write(root/'closing-test.json', inputs())
    jobs = []
    for arm in p.SECOND:
        weights = digest(root/('full-'+arm)/'final/adapters.safetensors')
        write(root/('closing-'+arm+'.json'), plan(arm, weights))
        jobs.append('closing-'+arm)
    return jobs


def grade(rows):
    out = []
    for (panel, t, key), a in zip(((panel, t, key) for panel, t in examples() for key in HINTS),
                                  rows, strict=True):
        require(a['id'] == t['id']+'/'+key, 'Different reminder')
        out.append(dict(g.assess(panel, t, a['text'], 'full'), id=a['id']))
    return dict(rows=out)


def insert_end(t, text):
    """Restore just one missing block closer. No comparisons to expected gate outputs."""
    if g.scope(t, text, 'full'):
        return None
    for m in re.finditer(r'\bend\b', text):
        candidate = text[:m.end()] + ' end' + text[m.end():]
        if g.scope(t, candidate, 'full'):
            return candidate
    return None


def surgery(full):
    out = []
    for job in full:
        for t, a, r in zip(h.tasks('blind'), job['result']['rows'], job['grade']['rows'], strict=True):
            if r['scope'] or t['obj'] != 'arbiter':
                continue
            text = insert_end(t, g.unwrap(a['text']))
            if text:
                out.append(dict(run=job['run'], id=t['id'], original=r['category'],
                                updated=g.assess('blind', t, text, 'full')))
    return out


def success(row):
    return row['scope'] and not row['fenced'] and row['passed']


def summarize(root, by_name, simulate):
    jobs = list(load('closing', root))
    metrics = {k: Counter() for k in ('arbiter', 'alarm')}
    for arm, run in zip(p.SECOND, jobs, strict=True):
        cfg = plan(arm, by_name['full-'+arm]['result']['adapter'])
        r = review.model(run, {cfg['train']: p.material('full')[0], cfg['test']: inputs()}, 'module_fit')
        require(run['run'] == 'closing-'+arm and r['plan'] == cfg and
                r['weights'] == by_name['full-'+arm]['result']['weights'], 'Different intervention')
        if simulate:
            require(grade(r['rows']) == run['grade'], 'Prompt regrade')
        rows = run['grade']['rows']
        for (panel, t), a, b in zip(examples(), rows[::2], rows[1::2], strict=True):
            count = metrics[t['obj']]
            count.update(n=1, won=success(b) and not success(a), lost=success(a) and not success(b))
            for k, x in zip(HINTS, (a, b), strict=True):
                require(x['id'] == t['id']+'/'+k, 'Invalid reminder pair')
                count.update({k+'_strict': success(x), k+'_scope': x['scope'],
                              k+'_measured': x['errors'] is not None if 'errors' in x else False,
                              k+'_damaged_pass': bool(t['mask']) and success(x)})
        for k, offset in zip(HINTS, (0, 1), strict=True):
            for a, b in zip(rows[offset::4], rows[offset+2::4], strict=True):
                metrics[a['id'].split('/')[0]][k+'_both'] += int(success(a) and success(b))
    fixes = list(load('insert', root))
    if simulate:
        require(fixes == surgery(load('full', root)), 'Different repair')
    return dict(cost=review.cost(jobs), effects=metrics, restored=len(fixes),
                before=Counter(r['original'] for r in fixes),
                after=Counter(r['updated']['category'] for r in fixes))


if __name__ == '__main__':
    print(*prepare(Path(sys.argv[1])), sep='\n')
