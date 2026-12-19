"""Add a use-specific view without rewriting frozen candidate flags or splitting groups."""
from collections import Counter,defaultdict
from .matched import require


def review(rows,totals):
    held = {r['joint'] for r in rows if r.get('study_role')=='reserved'}
    require(None not in held,'Unknown reserve origin')
    decisions = []
    pairs = defaultdict(set)
    for r in rows:
        reasons = []
        if r['status'] not in ('current','open-study','followup'):
            reasons.append(r['status'])
        if r.get('study_role')=='reserved':
            reasons.append('reserved')
        if r.get('joint') is None:
            reasons.append('unmapped')
        if not r.get('reviewed'):
            reasons.append('incomplete')
        if r.get('exclude'):
            reasons.append('prior_exclusion')
        if not r.get('candidate') or r.get('reward')!=1:
            reasons.append('no_positive')
        ok = not reasons
        if ok:
            require(r.get('source') and r.get('submitted') is True,'Unbound positive')
            pairs[r['source']].add(r['joint'])
        decisions.append(dict(trial=r['trial'],phase=r['phase'],joint=r['joint'],
                              source=r.get('source'),original_flag=r.get('candidate'),
                              positive_for_review=ok,exclusions=reasons,
                              shares_reserved_group=r['joint'] in held,
                              outside_reserve=ok and r['joint'] not in held))
    require(all(len(g)==1 for g in pairs.values()),'Repeated artifact crosses split')
    accepted = [r for r in decisions if r['positive_for_review']]
    isolated = [r for r in accepted if r['outside_reserve']]
    stats = dict(records=len(rows),original_flags=sum(bool(r.get('candidate')) for r in rows),
                 positive_for_review=len(accepted),unique=len(pairs),
                 by_phase=Counter(r['phase'] for r in accepted),
                 reserved_groups=sorted(held),outside_reserve=len(isolated),
                 distinct_outside=len({r['source'] for r in isolated}),
                 retired_flags=Counter(k for z in decisions if z['original_flag'] for k in z['exclusions']),
                 sensitivity=connectivity(rows,totals))
    return stats,decisions


def connectivity(rows,totals):
    """Reconstruct conservative unions; remove edge classes only as a diagnostic."""
    linked = {r['trial']:r for r in rows if r['joint'] is not None}
    groups = {r['inherited'] for r in linked.values()}
    require(len(linked)==totals['sessions'] and len(groups)==totals['groups_before'],
            'Incomplete lineage')
    output = {}
    for scenario in ('parents','plus_nontrivial','all'):
        parents = {k:k for k in groups}

        def root(k):
            while parents[k]!=k:
                k = parents[k]
            return k

        def union(keys):
            roots = sorted({root(k) for k in keys})
            for key in roots[1:]:
                parents[key] = roots[0]

        for x,y in totals['detached']:
            union([linked[x]['inherited'],linked[y]['inherited']])
        for entry in totals['collisions']:
            if scenario=='all' or (scenario=='plus_nontrivial' and entry['bytes']>3):
                union(entry['groups'])
        counts = Counter(root(r['inherited']) for r in linked.values())
        output[scenario] = dict(groups=len(counts),largest=max(counts.values(),default=0))
        if scenario=='all':
            require(all(root(r['inherited'])==r['joint'] for r in linked.values()),
                    'Cannot reproduce provenance graph')
    return output
