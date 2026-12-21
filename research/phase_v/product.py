"""Reconcile the inherited release, development waves and optional formal panel."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path

from research.phase_iv5.report import counts
from research.phase_iv6 import scorecard,stability,matrix
from research.phase_iv6.coverage import read,digest,require,freeze
from . import atlas,benchmark,links,sensitivity,suite


def decisions(records,previous):
    protected = {r['joint'] for r in records if r.get('study_role')=='reserved'}
    suite_groups = {r['joint'] for r in records if r.get('study_role') in ('standard','benchmark')}
    require(None not in protected|suite_groups,'Missing split identity')
    by_file = {}
    for row in records:
        t,g = row['trial'],row['joint']
        if row['phase']=='V':
            reasons = [label for label,condition in (
                ('panel',row['study_role'] in ('standard','reserved','benchmark')),('unmapped',not g),('incomplete',not row['reviewed']),
                ('not_eligible',not row['candidate']),('no_positive',row['reward']!=1),
                ('not_submitted',not row['submitted']),('public_gap',row['public_gap']),
                ('prior_exclusion',row.get('exclude'))) if condition]
        else:
            reasons = list(previous[t]['exclusions'])
            require(bool(not reasons)==previous[t]['positive_for_review'],'Changed historical decision')
        ok = not reasons
        h = row.get('source')
        if ok:
            require(row['reward']==1 and g and h,'Unlinked positive artifact')
        if h and g and (row.get('submitted') or ok):
            require(by_file.setdefault(h,g)==g,'Split submitted artifact')
        yield dict(trial=t,phase=row['phase'],joint=g,source=row.get('source'),
                   positive_for_review=ok,outside_reserve=ok and g not in protected,
                   outside_panels=ok and g not in protected|suite_groups,
                   shares_reserved_group=g in protected,shares_benchmark=g in suite_groups,
                   exclusions=reasons)


def usage(rows):
    return {k:dict(records=sum(r[k] for r in rows),
                   files=len({r['source'] for r in rows if r[k]}),
                   groups=len({r['joint'] for r in rows if r[k]}))
            for k in ('positive_for_review','outside_reserve','outside_panels')}


def coverage(rows,added):
    require(digest(atlas.DATA/'original.jsonl')==atlas.ORIGINAL,'Changed original requirements')
    profiles = matrix.current_configs([r for r in rows if r['phase']!='V'])
    profiles.update(r['config'] for r in added)
    match = lambda a:matrix.ALIASES.get(a,a)
    for before,after in zip(read(atlas.DATA/'original.jsonl'),
                            matrix.gaps(rows,list(matrix.new_starts()),profiles),strict=True):
        trials = [r for r in added if r['family'] in after['families'] and
                  match(r['activity'])==match(after['activity'])]
        require(before['id']==after['id'] and len(trials)==after['history']['records']-
                before['history']['records'],'Membership drift')
        yield dict(after,before=before['gaps'],trials=[r['trial'] for r in trials],
                   configurations=sorted({r['config'] for r in trials}))


def costs(batches):
    keys = ('tokens','output','cache','requests','launches','grade_s','request_s',
            'elapsed','peak_estimate_micro_cny','undiscounted_micro_cny')
    return {k:sum(b[k] for b in batches) for k in keys}


def build(prior,edits,root,index,pin,out,formal=None,formal_pin=None,extra=None,extra_pin=None):
    require(digest(index)==pin and not out.exists(),'Wrong manifest or occupied destination')
    require((formal is None)==(formal_pin is None),'Provide both formal manifest and digest')
    seen = set()
    old,versions,study,reports = atlas.load(prior/'ledger.jsonl',edits,root,list(read(index)),seen)
    reference = scorecard.eligibility(prior,{r['trial']:r for r in old})
    previous = {r['trial']:r for r in read(prior/'eligibility.jsonl')}
    totals = dict(development=costs([b for a in reports.values() for b in a['batches']]))
    official = []
    if formal is not None:
        official,batches = benchmark.collect(formal.parent,formal,formal_pin,seen,versions)
        totals['formal'] = costs(list(batches.values()))
        for r in official:
            r.update(status='open-study',role='benchmark',cohort=r['window'],
                     industrial_jobs=[],industrial_evidence=[])
            # Keep the same design identity across the two panels. Enrollment
            # in a common benchmark alone does not imply a shared implementation.
            r['panel_base'] = r['base']
            if r['component']=='legacy-panel':
                r['component'] = 'inherited/'+r['group']
            else:
                r['base'] = r['engineering_object']
    require((extra is None)==(extra_pin is None),'Provide both extra manifest and digest')
    repeats = []
    if extra is not None:
        from . import supplement
        repeats,receipts = supplement.collect(old,extra,extra_pin,seen,versions,official)
        totals['repeat'] = costs(receipts)
    added = study+official+repeats
    rows = old+added
    require(len({r['trial'] for r in rows})==len(rows) and
            len(seen)==sum(r['requests'] for r in added)==sum(t['requests'] for t in totals.values())
            and len(added)==sum(t['launches'] for t in totals.values()),'Repeated launch or request')
    snapshot = [dict(r) for r in old]
    graph = links.connect(rows,versions)
    checks = sensitivity.audit(snapshot,added,versions,graph)
    views = list(decisions(rows,previous))
    require(not any(r['outside_reserve'] and not previous[r['trial']]['outside_reserve']
                    for r in views if r['trial'] in previous),'Lost a protected relationship')
    current = list(coverage(rows,added))
    out.mkdir(parents=True)
    files = {'ledger':rows,'eligibility':views,'requirements':current}
    if official:
        files['scores'] = [benchmark.report(official)]
    result = dict(counts=counts(rows),study=stability.rates(study),added=stability.rates(added),
                  formal=stability.rates(official) if official else None,scope=dict(development=pin,
                  formal=formal_pin,original=atlas.ORIGINAL),lineage=graph,sensitivity=checks,
                  resources=totals,historical_eligibility=reference,all_views=usage(views),
                  new_views=usage([x for x in views if x['phase']=='V']),
                  original=Counter(k for r in current for k in r['before']),
                  remaining=Counter(k for r in current for k in r['gaps']),
                  files={name:freeze(out/(name+'.jsonl'),items) for name,items in files.items()})
    if repeats:
        result['scope']['extra'] = extra_pin
        result['repeat'] = stability.rates(repeats)
    return freeze(out/'summary.jsonl',[result])


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    for k in ('prior','edits','index','out'):
        p.add_argument(k,type=Path)
    p.add_argument('--sha256',required=True)
    p.add_argument('--formal',type=Path)
    p.add_argument('--formal-pin')
    p.add_argument('--extra',type=Path)
    p.add_argument('--extra-pin')
    a = p.parse_args()
    print(build(a.prior,a.edits,a.index.parent,a.index,a.sha256,a.out,a.formal,a.formal_pin,a.extra,a.extra_pin))
