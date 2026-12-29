"""Frozen external safety policy for historical repairs. No per-task learned thresholds."""
from collections import Counter
from functools import lru_cache
import os

from research.phase_vi.assets import require, pin
from research.phase_vii.generalization import handoff as h, handoff_tool as tool, systems
from research.phase_vii.generalization import handoff_replica, handoff_sources
from . import probes, field


@lru_cache(None)
def public(panel, obj, version, src, prefix):
    if panel == 'historical':
        verdict = systems.check(h.historical()[obj][1], src, 'public')
        require(verdict['category'] in ('pass','transition_mismatch','invalid_submission','compile_error'),
                'Unresolved public simulation')
        return verdict['category']=='pass'
    require(panel in ('replica','blind'), 'No public checker')
    api = handoff_sources if panel=='blind' else handoff_replica
    observed = probes.simulate(src, prefix, 33)
    return observed == tuple(tuple(api._MODELS[obj](version,seq)) for seq in probes.sequences(33))


def choose(draft, names, proposal, test, splice):
    edits = tool.patch(draft, names, proposal, 'context')
    candidates = probes.combine(draft, names, edits, None, 'model')
    # Equal programs are cached but the original must always have priority.
    candidates['dd'] = draft
    attempted = []
    for k in ('dd','aa','ad','da') if splice else ('dd','aa'):
        if k in candidates and pin(candidates[k]) not in attempted:
            attempted.append(pin(candidates[k]))
            if test(candidates[k]):
                return candidates[k], k, attempted
    return draft, 'fallback', attempted


def decisions(job):
    for t,a in zip(field._cases(),job['result']['rows'],strict=True):
        require(t['id']==a['id'], 'Misaligned predictions')
        def test(src):
            return public(t['panel'],t['obj'],t['version'],src,os.environ.get('IV'))
        for splice in (False,True):
            module, selection, tried = choose(t['draft'],t['names'],a['text'],test,splice)
            yield t, module, dict(run=job['run'],id=a['id'],panel=t['panel'],obj=t['obj'],
                                  chosen=selection, attempts=tried, splice=splice, file=pin(module))


def audit(jobs):
    selected = [row for job in jobs for row in decisions(job)]
    labels = {}
    for t,module,rec in selected:
        key = t['panel'],t['obj'],t['version'],pin(module)
        if key not in labels:
            labels[key]=field._verdict(t,module)['category']
        status=labels[key]
        require(status not in ('environment','unknown'), 'Unresolved post-selection verdict')
        yield dict(rec, damaged=t['role']=='bad', passed=status=='pass')


def summarize(rows):
    tables = {}
    for r in rows:
        key = r['run'].split('-')[-1]
        metric = 'splice' if r['splice'] else 'guard'
        counts = tables.setdefault(key,{}).setdefault(metric,Counter())
        fixed = r['damaged'] and r['passed']
        counts.update(n=1, checks=len(r['attempts']), damaged=r['damaged'], fixed=fixed,
                      clean=not r['damaged'], preserved=not r['damaged'] and r['passed'],
                      false_accept=r['chosen']!='fallback' and not r['passed'],
                      reverted=r['chosen']=='fallback', hit_single=fixed and r['chosen'] in ('ad','da'))
    return tables


def reconcile(rows, jobs):
    """Compare like-for-like functional verdicts, irrespective of the edit wrapper."""
    expected={(job['run'],r['id']):r for job in jobs for r in job['grade']['rows']}
    decisions={}
    differences={}
    for row in rows:
        key = row['run'],row['id']
        require(key in expected, 'Wrong historical query')
        pair=decisions.setdefault(key,{})
        require(row['splice'] not in pair and row['attempts'][0]==expected[key]['starter'],
                'Missing original or duplicate policy')
        pair[row['splice']]=row['attempts']
        method='splice' if row['splice'] else 'guard'
        group=row['run'].split('-')[-1]
        counts=differences.setdefault(group,{}).setdefault(method,Counter())
        before=expected[key]
        if before['reward'] is None:
            counts.update(unresolved=1)
        else:
            counts.update(n=1, won=row['passed'] and not before['passed'],
                          lost=not row['passed'] and before['passed'],
                          healthy=not row['damaged'] and row['passed'] and not before['passed'])
    require(set(decisions)==set(expected) and all(len(p)==2 and p[False]==p[True][:len(p[False])]
            for p in decisions.values()), 'Unpaired protection')
    return differences
