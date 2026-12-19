"""Freeze the untried configurations and the separate no-verdict follow-up.

Only the current suite is eligible. The original study and all its null
observations stay intact. A follow-up gets its own trial identity.
"""
from collections import Counter
from pathlib import Path
from . import budget,reader,suite
from .audio_suite import v,require

PIN = '14d54537ca1c3f38430d9aecfeb10bdda1caef40456b93c8f0a03e5b12266632'


def inventory(bundle):
    old = {}
    for row,doc in reader.load(Path(bundle),PIN):
        old.setdefault(row['config'],[]).append(row)
    counts = Counter()
    queue = []
    for key,entry in suite.catalog(suite.CURRENT).items():
        previous = old.get(key,[])
        if any(r['reward'] is not None for r in previous):
            counts['judged'] += 1
            continue
        kind = 'followup' if previous else 'untried'
        part = entry['slots'][0]
        profile,trial = part['profile'],part['trial']
        slot = suite.index(profile)[trial]
        queue.append(dict(config=key,profile=profile,trial=trial,reason=kind,
                          prior=sorted(r['trial'] for r in previous),
                          slot=dict(slot,trial='iv-extra-'+trial)))
        counts[kind] += 1
    require(counts==dict(judged=1165,untried=216,followup=90),'Changed universe')
    require(len({x['slot']['trial'] for x in queue})==len(queue),'Overlapping trials')
    return sorted(queue,key=lambda x:(x['reason']!='untried',x['profile'],x['config']))


def protocol():
    return dict(baseline=PIN,provider='deepseek',model='deepseek-flash',thinking='disabled',
                hypothesis='Can the remaining configurations yield a binary grade and do previously unjudged cases complete on a separate start?',
                selection='One fresh attempt per untried current configuration, then one per previously null-only configuration. No outcome-based replacements.',
                analysis='Report coverage and outcomes by profile and stratum. Include interruptions and nulls. Do not pool retests with the original experiment.',
                metrics=['submitted','reward','untested','repair','requests','tokens','seconds'],
                ordering='Untried first, then profile and configuration hash within each stratum.',
                concurrency=4,max_hours=6,token_stop=46000000,fee_stop_micro=136000000,
                max_requests=6120,max_grade_jobs=1836,
                halt='Stop on exhausted reservation, unknown receipt, insufficient funds, low disk, or inconclusive execution. No implicit retries.')
