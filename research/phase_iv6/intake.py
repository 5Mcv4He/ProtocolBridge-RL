"""Rebuild the original six coverage lists from the pinned IV.5 joint release."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys

from research.phase_iv5 import report
from .coverage import BASE, catalog, capacity, digest, freeze, order, read, require, snapshot

ARCHIVE = Path('experiments')
DIAGNOSTIC = ARCHIVE/'activity-v1/candidates.json'
ACTIVITY = ARCHIVE/'activity-v4/results/activities.csv'
PRODUCTION = ARCHIVE/'task-space-v1/production'


def candidates():
    with ACTIVITY.open() as f:
        active = {(r['base'],r['goal']) for r in csv.DictReader(f)}
    for x in json.loads(DIAGNOSTIC.read_text())['attempts']:
        if 'manifest_sha256' in x and (x['base'],x['goal']) not in active:
            yield dict(task=x['base'],activity=x['goal'],version=x['manifest_sha256'],
                       reason='no matching activity in v4',gate='positive and insufficient witnesses, fault observations')
    for fname in ['round1-materialization-result.json','round2-generation-result.json']:
        for row in json.loads((PRODUCTION/fname).read_text())['rows']:
            yield dict(task=row['task_id'],activity='router_generation',version=row['manifest_sha256'],
                       reason='static generation or superseded route',gate='fresh handshake, reset and retirement challenge')


def registry(records, original):
    lookup = {x['config']:x for x in original}
    groups = defaultdict(list)
    for r in records:
        p = r['phase']
        k = r.get('config')
        if k in lookup:
            bucket = 'A'
        elif p=='IV.5':
            bucket = 'B'
        elif p=='primary':
            bucket = 'C'
        else:
            bucket = 'D'
        # Without a configuration fingerprint, preserve the individual observation.
        groups[bucket, k or r['trial']].append(r)
    for (bucket,k),group in sorted(groups.items()):
        r = group[0]
        row = {n:r.get(n) for n in ('family','task','domain','role','base','activity','origin',
                                     'capability','file','initial','spec','verifier','feedback',
                                     'limits','runtime','joint','complexity')}
        row.update(scope=bucket,key=k,phases=sorted({z['phase'] for z in group}),
                   status=sorted({z['status'] for z in group}),
                   by_model={str(m):report.counts([z for z in group if z.get('model')==m])
                             for m in {z.get('model') for z in group}},
                   trials=sorted(z['trial'] for z in group))
        if bucket=='A':
            row.update(action='repeat' if lookup[k]['add'] else 'covered',core=True,
                       requested=lookup[k]['add'],profile=lookup[k]['profile'])
        elif bucket=='C':
            require(len(group)==6 and Counter(z['provider'] for z in group)=={'deepseek':3,'qwen':3},
                    'Mismatched historical pairing')
            stale = 'paused' in row['status']
            row.update(action='challenge' if stale else 'requalify',core=True,
                       requested=None if stale else 2)
        elif 'reserved' in {z.get('study_role') for z in group}:
            row.update(action='isolate',core=False,requested=0)
        elif bucket=='B':
            row.update(action='calibrate by family',core=False,requested=max(0,3-len(group)))
        else:
            row.update(action='check open profile' if 'open-study' in row['status'] else
                       'retain historical evidence',core=False,requested=None)
        row['mean_tokens'] = next((round(z['tokens']/z['metered']) for m,z in row['by_model'].items()
                                   if m=='deepseek-flash' and z['metered']),None)
        yield row


def build(ledger,out,cells=None):
    records = list(read(ledger))
    original = snapshot(records,cells if cells is not None else catalog())
    inventory = list(registry(records,original))
    size = Counter(x['scope'] for x in inventory)
    require((size['A'],size['B'],size['C'])==(1471,741,148),'Scope drift')
    require(sum(len(x['trials']) for x in inventory)==8390,'Unassigned history')
    queue = list(order(original))
    require(len(queue)==len({x['trial'] for x in queue})==2689,'Repeat deficit changed')
    out.mkdir()
    projections = dict(original=original,queue=queue,registry=inventory,
                       candidates=list(candidates()),needs=list(read(Path(__file__).with_name('needs.jsonl'))))
    pins={name:freeze(out/(name+'.jsonl'),items) for name,items in projections.items()}
    summary=dict(base=BASE,history=digest(ledger),files=pins,scope=size,
                 trials={b:sum(len(x['trials']) for x in inventory if x['scope']==b) for b in size},
                 phase=Counter(r['phase'] for r in records),totals=report.counts(records),
                 starts=Counter(x['starts'] for x in original),audited=Counter(x['reviewed'] for x in original),
                 null_cells=sum(not x['binary'] for x in original),capacity=capacity(records),
                 raw_deficit=sum(max(0,3-x['starts']) for x in original),
                 checked_deficit=len(queue),tokens=sum(x['forecast'] for x in queue),
                 unmatched=len(projections['candidates']),requirements=len(projections['needs']))
    with (out/'intake.json').open('x') as stream:
        print(json.dumps(summary,sort_keys=True,indent=2),file=stream)
    return summary


if __name__=='__main__':
    print(build(Path(sys.argv[1]),Path(sys.argv[2]))['scope'])
