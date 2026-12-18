"""Leave one design series out, including collisions with both earlier releases."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path

from research.phase_iii import lineage
from . import delivery,reader,sources
from .reader import require


def group_table(items):
    groups = defaultdict(Counter)
    for r in items.values():
        series = r['cohort'].split('-')[0] if r['release']=='iv' else r['release']
        groups[r['joint']][series] += 1
    return groups


def partition(items,source):
    # Only the target series enters evaluation. Every transitively linked
    # non-target row is quarantined. Other rows still need quality review.
    panel = {k for k,r in items.items()
             if r['release']=='iv' and r['cohort'].split('-')[0]==source}
    require(panel,'Unknown source')
    blocked = {items[k]['joint'] for k in panel}
    for key,r in sorted(items.items()):
        role = ('evaluation' if key in panel else
                'quarantine' if r['joint'] in blocked else 'separate')
        yield dict(trial=key,release=r['release'],group=r['joint'],role=role)


def recover(base,previous,bundle,pin):
    old = list(lineage.records(base,previous,sources.PIN))
    current = reader.load(bundle,pin)
    raw = [(dict(r,keep_together=r['family']),d) for r,d in current]
    summary,items = lineage.reconcile(old+list(delivery.joined(raw)))
    manifest = json.loads((bundle/'manifest.json').read_bytes())
    require(manifest['prior']==[lineage.PRIOR,sources.PIN] and
            manifest['lineage']==json.loads(json.dumps({k:summary[k] for k in (
                'sessions','groups_before','groups_after','largest')})),'Closure drift')
    require(all(items[r['trial']]['joint']==r['keep_together'] for r,d in current),
            'Release member mismatch')
    return summary,items


def audit(summary,items):
    series = sorted({r['cohort'].split('-')[0] for r in items.values() if r['release']=='iv'})
    families = {r['inherited'] for r in items.values() if r['release']=='iv'}
    out = {}
    for key in series:
        roles = list(partition(items,key))
        out[key] = dict(roles=Counter(x['role'] for x in roles),
                        linked_exclusions=Counter(x['release'] for x in roles if x['role']=='quarantine'))
    return dict(series=out,groups=group_table(items),sessions=len(items),
                bridges=[x for x in summary['collisions'] if families.intersection(x['groups'])])


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ('combined','study','released'):
        cli.add_argument(name,type=Path)
    cli.add_argument('--sha256',required=True)
    cli.add_argument('--hold')
    a = cli.parse_args()
    summary,items = recover(a.combined,a.study,a.released,a.sha256)
    if a.hold:
        for row in partition(items,a.hold):
            print(json.dumps(row,sort_keys=True))
    else:
        print(json.dumps(audit(summary,items),indent=2,sort_keys=True))
