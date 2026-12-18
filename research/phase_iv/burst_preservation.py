"""Offline repair quality on all public burst output bits, not just the first failure."""
import argparse
from pathlib import Path
from collections import Counter
import json
from . import budget,burst_suite as lib,edge,instrument_study
from .audio_suite import require


def analyze(prefix):
    # Only extend the observer in this analysis process. No live grade or new feedback.
    profile = (lib,'writing,reading,checked,wrong,seen',11,
               'rst flush clear wc wa wv wd mask rc ra rv rd')
    require(edge.PROFILES.setdefault('burst_audit',profile)==profile,'Different observer')
    groups = {name:Counter() for name in 'ABCD'}
    cases = []
    for r,d in budget.records('burst-scope'):
        usage = instrument_study.usage(d)
        outcome = edge.review(d,prefix)
        group = groups[r['arm']]
        group['sessions'] += 1
        group['exposed'] += usage['sessions_exposed']
        done = outcome['delivery']
        if done and 'broken' in done:
            group['comparable_deliveries'] += 1
            group['new_damage_final'] += bool(done['broken'])
        for z in outcome['changes']:
            group['changes'] += 1
            if 'broken' not in z:
                group['unresolved'] += 1
                continue
            group['same_behavior'] += not z['changed']
            if not z['first_fixed']:
                continue
            group['removed_first'] += 1
            group['all_public_fixed'] += z['after']==0
            group['broke_other'] += bool(z['broken'])
            if z['broken']:
                cases.append(dict(trial=r['trial'],**z))
    require(all(s['sessions']==56 for s in groups.values()),'Incomplete experiment')
    return dict(groups=groups,examples=cases)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path)
    print(json.dumps(analyze(cli.parse_args().prefix),indent=2))
