"""Reconstruct the shared RTL and scoreboard repair panel before reading results."""
from argparse import ArgumentParser
from collections import Counter
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import digest, freeze, read, require
from . import clock_review, clocked_bank, clocked_entry, consume, interruptions
from .rule_pairs import PIN, release, sem

DATA = release.DATA/'clock-wave'
PLAN = '9c9f102836e8c2cd639cc3e5905354c45ec3c76bc0dbc591921bf46c7ac1f17d'


def panel(bank):
    settled = {i['key'] for i, _, _ in clocked_bank.BRIDGE.catalog()}
    jobs = {}
    for item, slot, (_, _, _, (row, _, _, _, _)) in bank.catalog():
        key = item['key']
        if key in settled:
            continue
        # seen_input records an exact spec+starter lookup at enrollment only.
        # Some starter bytes are historical submissions.
        jobs[key] = dict(problem=key, group=sem.key(row['problems']), panel=PIN,
                         verifier=row['verifier'], spec=slot['spec'], initial=slot['initial'],
                         family=row['family'], observer=row['observer'], parent=row['parent'],
                         seen_input=False)
    require(len(jobs)==122 and len(settled)==2 and
            Counter(Counter(j['group'] for j in jobs.values()).values())=={2:61},
            'Unmatched clock panel')
    return jobs


def schedule(bank):
    jobs = panel(bank)
    index = {i['key']:(i, s) for i, s, _ in bank.catalog()}
    for wave in range(1, 4):
        def order(j):
            return sem.key(wave, j['group']), sem.key(wave, j['problem'])
        for n, job in enumerate(sorted(jobs.values(), key=order)):
            i, slot = index[job['problem']]
            identity = sem.key('planned-pair', wave, job)
            start = 0 if n < 2 else 2 + (n-2)//12*12
            yield dict(batch=f'clockv5-w{wave}-{start:03d}', trial=f'clockv5-w{wave}-{n:03d}',
                       wave=wave, group=job['group'], problem=job['problem'], config=i['config'],
                       planned=sem.key('clockv5', identity, slot))


def roster(bank):
    rows = list(schedule(bank))
    with TemporaryDirectory() as tmp:
        require(freeze(Path(tmp)/'jobs.jsonl', rows)==PLAN, 'Schedule drift')
    return [(key, list(items)) for key, items in groupby(rows, key=lambda j:j['batch'])]


def batch(bank, folder, ref, jobs, seen, prefix):
    name = jobs[0]['batch']
    require(ref['batch']==name, 'Wrong batch')
    catalog = {i['key']:(i, slot) for i, slot, _ in bank.catalog()}
    pairs = []
    for job in jobs:
        i, slot = catalog[job['problem']]
        require(job['config']==i['config'] and job['batch']==name, 'Changed selection')
        pairs.append((i, dict(slot, trial=job['trial'])))
    path = folder/name/'records.jsonl'
    docs = list(read(path))
    candidates = []
    for doc, (_, slot) in zip(docs, pairs, strict=True):
        require(doc['slot']==slot, 'Changed problem or trial')
        audit = doc['audit']
        if audit['reward']==0 and any(t['source_sha256']==audit['source'] and t['reward']==1
                                     for t in doc['public'].values()):
            candidates.append((slot, doc['submission']))
    with clock_review.review(bank, candidates, prefix) as gaps:
        rows, stats = interruptions.verify_batch(folder, ref, pairs, seen)
        require(set(gaps)=={r['trial'] for r in rows if r['public_gap']}, 'Unconfirmed public gap')
    require(docs==list(read(path)), 'Changed records during replay')
    return [dict(r, **{k:job[k] for k in ('wave','group','batch','problem','planned')},
                 gap=gaps.get(r['trial'])) for job, r in zip(jobs, rows, strict=True)], stats


def history(folder, refs, prefix):
    bank = clocked_entry.qualified(channels=True)
    seen = set()
    for (_, jobs), ref in zip(roster(bank), refs, strict=True):
        rows, stats = batch(bank, folder, ref, jobs, seen, prefix)
        yield rows, stats


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out', type=Path)
    args = cli.parse_args()
    selected = roster(clocked_entry.qualified(channels=True))
    print(freeze(args.out, [r for _, jobs in selected for r in jobs]))
