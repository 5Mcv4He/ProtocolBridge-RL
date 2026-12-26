"""Join evidence by session and source. Pin distances are not replacement labels."""
from collections import Counter, defaultdict
import json
from statistics import pvariance
from .archive import load
from research.phase_vi.assets import require


def diagnose():
    atlas = {r['key']:r for r in load('atlas')}
    changes = defaultdict(Counter)
    subjects = set()
    for r in load('peer_edits'):
        k = r['key']
        require(k in atlas and r['family']==atlas[k]['family'] and
                r['before']+r['broken']==r['after']+r['fixed'], 'Edit gap')
        subjects.add(k)
        counts = changes[r['family']]
        counts['edits'] += 1
        counts['first_removed'] += r['first_removed']
        counts['broke_after_fix'] += int(r['first_removed'] and r['broken']>0)
        counts['fewer_errors_but_regression'] += int(r['broken']>0 and r['after']<r['before'])
        counts['zero_after'] += r['after']==0
    finals = {r['key']:r for r in load('peer_final')}
    stress = {r['key']:r for r in load('stress')}
    for k,r in finals.items():
        require(atlas[k]['final']==r['sha'] and atlas[k]['reward']==0, 'Final drift')
    scans = {}
    joined = Counter()
    for a,b in zip(load('scan'),load('serial'),strict=True):
        k=a['key']
        require(k==b['key'] and a['sha']==atlas[k]['final'] and a['reward']==atlas[k]['reward'],
                'Terminal identity mismatch')
        if a['status']!='resolved' or a['reward']!=0:
            continue
        key = a['task'],a['sha']
        pair = len(a['failed']),len(b['failed'])
        if key in scans:
            require(scans[key]==pair,'Unstable grade')
        scans[key] = pair
        if k not in finals or finals[k]['errors']:
            continue
        joined['initial_blind_with_legal_recheck'] += 1
        joined['revealed_by_legal_grid'] += int(sum(pair)>0)
        if not stress[k]['clean']:
            joined['arbitrary_pins_no_consensus'] += 1
        elif not stress[k]['hits']:
            joined['missed_even_after_stress'] += 1
    early = [1-x/128 for x,y in scans.values()]
    late = [1-y/32 for x,y in scans.values()]
    # Compare all pairs of distinct failed artifacts within each contract, not across designs.
    order = Counter()
    for i,(ka,(a,b)) in enumerate(scans.items()):
        for kb,(c,d) in list(scans.items())[:i]:
            if ka[0]!=kb[0]:
                continue
            sign = (a-c)*(b-d)
            order['conflict' if sign<0 else 'aligned' if sign>0 else 'tie_on_either'] += 1
    return dict(subjects=len(subjects),by_family=changes,overlap=joined,
                failed_scan_variance=dict(strict=0,grid=pvariance(early),serial=pvariance(late)),
                within_contract_failed_pairs=order)



def preferences():
    """Propose on the first grid, then veto with new schedules. Neither program passes."""
    from itertools import combinations
    from .legal import GRID
    from .serial import GRID2
    reserve = {r['task'] for r in load('transfer')}
    reserve.update(p for r in load('wave') for p in r['parents'])
    sets = defaultdict(dict)
    fresh = {x['key']:x for x in load('multi')}
    for a,b in zip(load('scan'),load('serial'),strict=True):
        require(a['sha']==b['sha'] and a['key']==b['key'], 'Different submissions')
        if a['status']=='resolved' and a['reward']==0 and a['sha'] not in reserve:
            diffs = tuple(frozenset(r['failed']) for r in (a,b))
            require(diffs[0] <= set(range(len(GRID))) and diffs[1] <= set(range(len(GRID2))),
                    'Unknown schedule')
            sets[a['task']].setdefault(a['sha'],(diffs,a['key']))
    for task,rows in sorted(sets.items()):
        for lo,hi in combinations(sorted(rows),2):
            left,x = rows[lo]
            right,y = rows[hi]
            if right[0] < left[0]:
                left,right,x,y,lo,hi = right,left,y,x,hi,lo
            if left[0] < right[0]:
                require((fresh[x]['sha'],fresh[y]['sha'])==(lo,hi),'Challenge identity mismatch')
                extra = sorted(set(fresh[x]['failed'])-set(fresh[y]['failed']))
                yield dict(task=task,preferred_id=x,other_id=y,preferred_sha=lo,other_sha=hi,
                    first_grid_fixed=sorted(right[0]-left[0]),serial_fixed=sorted(right[1]-left[1]),
                    serial_regressions=sorted(left[1]-right[1]),serial_survived=left[1] <= right[1],
                    survived=left[1] <= right[1] and not extra,
                    multiscan_regressions=extra,strict=[0,0],use='review_only')


def preference_counts():
    stats = Counter()
    used = set()
    proposed = set()
    for item in preferences():
        stats['proposed'] += 1
        proposed.update([item['preferred_sha'],item['other_sha']])
        lost = int(bool(item['multiscan_regressions']))
        stats['extra_veto'] += lost
        if item['serial_survived']:
            stats['new_veto_after_serial'] += lost
            stats['new_veto_after_both_strict'] += lost*bool(item['serial_fixed'])
            stats['no_new_failure'] += 1
            stats['also_strict_subset'] += int(bool(item['serial_fixed']))
            files = {item['preferred_sha'],item['other_sha']}
            if item['survived'] and used.isdisjoint(files):
                stats['greedy_disjoint'] += 1
                used.update(files)
        else:
            stats['veto'] += 1
    controls = list(load('multi-controls'))
    require(len({(r['task'],r['label']) for r in controls})==64 and
            all(bool(r['failed'])==(r['label'] not in ('reference','parallel')) for r in controls),
            'Multi-scan control failure')
    for a,b in zip(load('multi'),load('scan'),strict=True):
        require(all(a[k]==b[k] for k in ('key','sha','task','reward','status')), 'Scan mismatch')
        if a['status']=='resolved':
            stats['positive_rejections' if a['reward'] else 'negative_detections'] += int(bool(a['failed']))
            stats['all_schedules_failed'] += int(len(a['failed'])==32)
    stats['distinct_candidate_files'] = len(proposed)
    return stats


if __name__=='__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pairs',action='store_true')
    if p.parse_args().pairs:
        for item in preferences():
            print(json.dumps(item))
    else:
        print(json.dumps(dict(mechanisms=diagnose(),preferences=preference_counts())))
