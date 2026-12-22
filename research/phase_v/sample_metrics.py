"""Describe starts, disruptive edits and aligned trials, keeping null outcomes in scope."""
from collections import Counter, defaultdict

from research.phase_iv6.coverage import require
from .clock_metrics import grouped, stability, success


def counts(rows):
    finals = [r['cross']['final'] for r in rows if r['submitted']]
    paths = [r['cross']['edits'] for r in rows]
    first = [edits[0] if edits else None for edits in paths]
    return dict(n=len(rows), submitted=len(finals), correct=sum(r['reward']==1 for r in rows),
                failed=sum(r['reward']==0 for r in rows), null=sum(r['reward'] is None for r in rows),
                complete=sum(r['reviewed'] for r in rows), interrupted=sum(r['interrupted'] for r in rows),
                first_public=Counter(str(r['first']) for r in rows),
                untested=sum(r['untested'] for r in rows), repair=sum(r['repair'] for r in rows),
                rejected_public_pass=sum(r['public_gap'] for r in rows),
                first_edit_success=sum(map(success,first)), edits=sum(map(len,paths)),
                lost_before_submission=sum(success(stage) and r['reward']!=1
                                           for stage,r in zip(first,rows,strict=True)),
                regression=sum(any(success(x) and y['assigned']['reward']==0
                                   for x,y in zip(edits,edits[1:])) for edits in paths),
                other_rule=sum(success(x,'alternate') for x in finals if 'alternate' in x),
                configs=len({r['config'] for r in rows}),
                labels=Counter(str(r['category']) for r in rows),
                files=len({x['source'] for x in finals}),
                successes=len({x['source'] for x in finals if success(x)}),
                tokens=sum(r['tokens'] for r in rows),
                stability=stability([dict(r,problem=(r['panel'],r['config'])) for r in rows]))


def contrast(rows):
    """Compare two incompatible specs. State faults carry a rule-specific cue."""
    groups = defaultdict(list)
    for r in rows:
        groups[r['pair'],r['wave']].append(r)
    results = Counter()
    consistent = Counter()
    for (pair,_),block in groups.items():
        a,b = block
        require(a['cross']['other']==b['config'] and b['cross']['other']==a['config']
                and a['spec']!=b['spec'] and a['family']==b['family']
                and (a['initial']==b['initial'])==(a['origin']!='state'), 'Mismatched rules')
        results['pairs'] += 1
        for stage in ('first','final'):
            x,y = [(r['cross']['edits'] or [None])[0] if stage=='first' else r['cross']['final']
                   for r in block]
            same = bool(x and y and x['source']==y['source'])
            both = success(x) and success(y)
            require(not (same and both),'Indistinguishable specs')
            results[stage+'_identical'] += int(same)
            results[stage+'_both'] += int(both)
            if stage=='final':
                consistent[pair] += int(both)
    return dict(results, waves_both=Counter(consistent.values()))


def matched(base,treatment,key):
    index = {(r[key],r['wave']):r for r in base}
    require(len(index)==len(base) and len({(r[key],r['wave']) for r in treatment})==len(treatment),
            'Ambiguous matched observations')
    table = Counter()
    for r in treatment:
        b = index[r[key],r['wave']]
        require((b['task'],b['spec'],b['limits'])==
                (r['task'],r['spec'],r['limits']), 'Different task or limit')
        if key=='parent':
            require(b['initial']==r['initial'],'Unmatched draft')
        else:
            require(b['verifier']==r['verifier'],'Scorer changed with starter')
        table['both' if r['reward']==b['reward']==1 else 'treatment_only' if r['reward']==1
              else 'base_only' if b['reward']==1 else 'neither'] += 1
    return dict(n=len(treatment),**table)


def report(rows):
    arms = defaultdict(list)
    for r in rows:
        if r['panel']=='scope':
            arms['observed' if r['stem']=='scope' else 'concurrent'].append(r)
            continue
        arm = r['origin'] if r['stem']=='sample' else r['activity'] if r['stem']=='split' else r['stem']
        arms[arm].append(r)
    comparisons = {}
    for key,group in arms.items():
        if key!='shared' and group[0]['stem'] in ('sample','common','status'):
            comparisons[key] = matched(arms['shared'],group,'task' if group[0]['stem']=='sample' else 'parent')
    if 'observed' in arms:
        comparisons['observed_vs_concurrent'] = scope_pairs(arms['concurrent'],arms['observed'])
    return dict(all=counts(rows),arms={a:counts(x) for a,x in arms.items()},
                by_family={k:counts(v) for k,v in grouped(rows,'family').items()},
                by_role={k:counts(v) for k,v in grouped(rows,'activity').items()},
                pairs={a:contrast(x) for a,x in arms.items() if x[0]['stem'] not in ('split','scope')},
                matched=comparisons)


def scope_pairs(base,visible):
    """Use all of each parent's repeats. No Cartesian product or conditioning on valid answers."""
    lookup = {(r['parent_trial'],r['wave']):r for r in base}
    outcomes, parents = Counter(),Counter()
    for r in visible:
        parent = r['parent_trial']
        control = lookup.pop((parent,r['wave']))
        require(all(control[k]==r[k] for k in ('task','initial','limits','verifier','family')) and
                control['spec']!=r['spec'], 'Not a fixed-stimulus comparison')
        a,b = control['reward']==1,r['reward']==1
        outcomes['both' if a and b else 'base_only' if a else 'trace_only' if b else 'neither'] += 1
        parents[parent] += int(b)-int(a)
    require(not lookup and len(parents)==12 and len(base)==len(visible)==36,'Incomplete contrast')

    def diagnostics(rows):
        stats = Counter()
        for r in rows:
            x = r['cross']['final']
            if x is None:
                stats['missing'] += 1
            elif 'invalid' in x['diagnostics']:
                stats[x['diagnostics']['invalid']] += 1
            else:
                stats['valid'] += 1
                for k in ('matches','fixed','regressions'):
                    stats[k] += len(x['diagnostics'][k])
        return stats
    return dict(n=len(base),outcomes=outcomes,change_per_parent=Counter(parents.values()),
                control=diagnostics(base),trace=diagnostics(visible))
