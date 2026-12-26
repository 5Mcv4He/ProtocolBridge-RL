"""Audit a weak behavioral reward without substituting it for the engineering verdict."""
from collections import Counter
import json

from .archive import load
from .legal import effects, AXES, GRID
from .preservation import turnover
from research.phase_vi.assets import require


def audit():
    finals = list(load('peer_final'))
    weak = list(load('stress'))
    edits = list(load('peer_edits'))
    require({x['key'] for x in weak}=={x['key'] for x in finals if not x['errors']},
            'Wrong escalation set')
    clean = [x for x in weak if x['clean']]
    clean_count = Counter()
    for r in clean:
        for k in ('legacy','wide','biased'):
            for depth in (3,6,12):
                d = r['hits'].get(k)
                clean_count[k+str(depth)] += int(bool(d and d['cycle']<=depth))
    clean_count['wide_only'] = sum('wide' in x['hits'] and 'legacy' not in x['hits'] for x in clean)
    clean_count['legacy_only'] = sum('wide' not in x['hits'] and 'legacy' in x['hits'] for x in clean)
    for grid in ('legal2','serial'):
        controls = [x for x in load('controls') if x['grid']==grid]
        require(len({(x['task'],x['label']) for x in controls})==64 and all(
            (x['label'] in ('reference','parallel')) == (x['failed']==[]) for x in controls),
            'Legal/negative controls not separated')
    index = {}
    flips = Counter()
    cells = Counter()
    for x,y in zip(load('scan'),load('serial'),strict=True):
        require(all(x[k]==y[k] for k in ('key','task','sha','status','reward')), 'Unpaired scans')
        if x['status']!='resolved':
            cells[x['status']] += 1
            continue
        positive = x['reward']==1
        cells['positive' if positive else 'negative'] += 1
        cells['false_reject'] += positive and bool(x['failed'] or y['failed'])
        if positive:
            continue
        cells['passive_miss'] += not x['failed']
        cells['serial_miss'] += not y['failed']
        cells['joint_miss'] += not (x['failed'] or y['failed'])
        key = x['task'],x['sha']
        if key in index:
            require(index[key]==(x['failed'],y['failed']), 'Inconsistent repeat')
            continue
        index[key] = x['failed'], y['failed']
        for k,tests in effects(x['failed']).items():
            flips[k] += bool(tests)
    prior = {tuple(sorted(x['pair'])) for x in load('wave')}
    seen = set()
    for row in load('transfer'):
        k = row['contract'], row['task']
        miss = GRID.index(tuple(row['miss']))
        hit = GRID.index(tuple(row['hit']))
        require(hit in index[k][0] and miss in effects(index[k][0])[row['axis']]
                and hit-miss==1<<(len(AXES)-1-AXES.index(row['axis'])), 'Bad contrast')
        sig = tuple(sorted(row['pair']))
        require(len(set(sig))==2 and sig not in prior|seen,'Overlapping byte outputs')
        seen.add(sig)
    return dict(pin_comparable=len(finals),blind=len(weak),clean=len(clean),any=sum(bool(x['hits']) for x in clean),
                short_long=clean_count,edits=len(edits),fixed_first=sum(x['first_removed'] for x in edits),
                regress_after_fix=sum(x['first_removed'] and bool(x['broken']) for x in edits),
                moved=sum(x['moved'] for x in edits),same_error_set=sum(x['unchanged'] for x in edits),
                legal=cells, distinct_negatives=len(index),axis_flips=flips, transfer=len(seen),
                detected_either=sum(bool(a or b) for a,b in index.values()))


if __name__=='__main__':
    print(json.dumps(audit(),sort_keys=True))
