"""Measure repeats without silently replacing interruptions or borrowing older successes."""
from collections import Counter, defaultdict
from math import comb
from statistics import mean

from research.phase_iv5 import report
from .coverage import require


def rates(rows):
    require(rows and len(rows)==len({r['trial'] for r in rows}), 'Empty or repeated observations')
    metrics = report.counts(rows)
    require(not metrics['unknown'] and metrics['submission_known']==len(rows), 'Missing observation')
    n = len(rows)
    good, bad, submitted = (metrics[k] for k in ('success','failed','submitted'))
    binary = good+bad
    require(all((r['reward'] is None or r['submitted']) and
                (not r.get('repair') or r['reward']==1) for r in rows), 'Inconsistent delivery')
    first = [r for r in rows if r.get('first') not in (None,'NONE')]
    passes = sum(r['first']=='PASS' for r in first)
    metered = metrics['metered']==n
    return dict(metrics, binary=binary, binary_coverage=binary/n,
                submit_rate=submitted/n, submitted_null=submitted-binary, unsubmitted=n-submitted,
                first_tested=len(first), first_pass=passes, first_pass_all=passes/n,
                first_pass_tested=passes/len(first) if first else None,
                delivery_success=good/submitted if submitted else None,
                distinct_success=len({r['source'] for r in rows if r['reward']==1 and r.get('source')}),
                requests=sum(r['requests'] for r in rows),
                failure_modes=Counter(r['category'] for r in rows if r['reward']==0),
                null_stops=Counter(r.get('stop') or r.get('disposition') or 'unknown' for r in rows if r['reward'] is None),
                repairs_all=metrics['repair']/n if metrics['repair_known']==n else None,
                tokens_per_success=metrics['tokens']/good if good and metered else None,
                missing_sensitivity=[good/n,1-bad/n])


def repeats(rows):
    # One vote per eligible configuration. Null counts as no correct delivery.
    groups = defaultdict(list)
    for r in rows:
        require(r['config'] and r['trial'], 'Unidentified trial')
        groups[r['config']].append(r)
    require(len(rows)==len({r['trial'] for r in rows}), 'Repeated launch')
    by_k = defaultdict(list)
    states = Counter()
    for g in groups.values():
        require(len({(r['model'],r['provider']) for r in g})==1,'Mixed service')
        n = len(g)
        correct = sum(r['reward']==1 for r in g)
        wrong = sum(r['reward']==0 for r in g)
        states['mixed' if correct and wrong else 'all_success' if correct==n else
               'all_failure' if wrong==n else 'only_null' if not correct+wrong else 'partial'] += 1
        for k in (1,2,3,5,10,20):
            if n>=k:
                by_k[k].append(1-comb(n-correct,k)/comb(n,k))
    return dict(starts=Counter(map(len,groups.values())),states=states,
                pass_at={k:dict(configurations=len(v),mean=mean(v)) for k,v in by_k.items()})


def progress(original, old, new):
    """Separate original support, pooled exposure and actual additional receipts."""
    require(len({r['config'] for r in original})==len(original), 'Repeated cell')
    keys = {r['config'] for r in original}
    history = [x for x in old if x.get('config') in keys]
    require(all(x['config'] in keys for x in new), 'Out-of-scope promotion')
    merged = history+new
    groups = defaultdict(list)
    for r in merged:
        groups[r['config']].append(r)
    deficits = []
    hist = {r['trial']:r for r in history}
    require(len(hist)==len(history) and set(hist)=={t for x in original for t in x['history']},
            'Changed baseline history')
    for x in original:
        k = x['config']
        g = groups[k]
        require(sorted(r['trial'] for r in g if r['trial'] in hist)==x['history'],'Bad trial association')
        reviewed = sum(r['reviewed'] for r in g)
        deficits.append(dict(config=k,profile=x['profile'],task=x['task'],before=x['starts'],
                             starts=len(g),reviewed=reviewed,needed=max(0,3-reviewed),
                             binary=sum(r['reward'] in (0,1) for r in g),
                             correct=sum(r['reward']==1 for r in g)))
    return dict(original=repeats(history), fresh=repeats(new), exposure=repeats(merged),
                audited=Counter(x['reviewed'] for x in deficits),
                still_only_null=sum(x['binary']==0 for x in deficits),
                remaining=sum(x['needed'] for x in deficits), cells=deficits)
