"""Produce a review queue without reading held-out grades or treating a trace as training-ready."""
from collections import defaultdict
import json

from research.activity_v3 import collect, stats
from research.activity_mechanisms_v3 import analyze
from scripts.activity_pool_v3 import catalog
from task_families.diagnostics_v3.pool import HOME, require, read, sha


def components(tags):
    """Group by transitive overlap. Sharing a parent, fault bank or artifact is enough."""
    owner = {}
    groups = {}
    for key, ids in sorted(tags.items()):
        require(ids,'Missing ancestry')
        group = {key}
        for tag in ids:
            if tag in owner:
                group.update(groups[owner[tag]])
            owner[tag] = key
        for member in group:
            groups[member] = group
    return sorted({tuple(sorted(v)) for v in groups.values()})


def correction(tests, final, reward):
    # Always check the original syntax failure as well as the actual accepted retest.
    return bool(reward==1 and any(a['received'] and a['status']=='INVALID' and a['sha256']!=final
            and any(b['received'] and b['status']=='PASS' and b['sha256']==final and b['action']>a['action']
                    for b in tests) for a in tests))


def grammar(rows):
    from task_families.serial_assertions_v1.property import parse as strict
    from task_families.serial_assertions_v2.grouping import parse as extended
    def accepts(parse, raw):
        try:
            parse(raw)
            return True
        except ValueError:
            return False
    checks = []
    for r in rows:
        for test in r['tests']:
            file = HOME/'R/exchange'/r['trial_id']/'artifacts'/(test['sha256']+'.txt')
            require(sha(file)==test['sha256'],'Wrong property bytes')
            raw = file.read_bytes()
            old, new = accepts(strict,raw), accepts(extended,raw)
            require((test['status']!='INVALID')==(new if r['task_id'].endswith('_v2') else old),
                    'Wrong grammar')
            checks.append(dict(trial=r['trial_id'],action=test['action'],source=test['sha256'],
                               accepted_strict=old,accepted_grouped=new,observed=test['status']))
    return checks


def report():
    _, trials = collect()
    evidence = {v['trial']:v for v in analyze()}
    pool = {}
    for entry in catalog():
        pool[entry['task_id']] = entry
        if entry.get('grouped_profile'):
            pool[entry['grouped_profile']['task_id']] = entry
    parents, sources = {}, {}
    for f in sorted(HOME.glob('*/results.json')):
        for plan, row in zip(read(HOME/(f.parent.name+'-plan.json'))['episodes'],read(f)['rows']):
            parents[row['trial_id']] = plan
            sources[row['trial_id']] = row
    items = []
    tags = {}
    observed = defaultdict(list)
    for row in trials:
        eid = row['trial']
        data, plan = sources[eid], parents[eid]
        detail = evidence[eid]
        entry = pool[row['task']]
        require(entry['base']==row['base'] and entry['goal']==row['goal'],'Changed parent')
        row['strict_chain'] = detail.get('strict_chain')
        domain = entry['domain']
        # Serial assertions share checker definitions and parity/timing mutants.
        family = 'serial_assertion' if entry['verification']=='sva_replay' else domain
        tags[eid] = {'parent:'+row['base'],'lineage:'+family}
        if row['final'] and row['trusted']:
            tags[eid].add('artifact:'+row['final'])
        for test in data['tests']:
            # A common invalid placeholder such as [] is not evidence of shared engineering work.
            if test['status'] in ('PASS','FAIL'):
                tags[eid].add('artifact:'+test['sha256'])
                observed[test['sha256']].append((eid, row['goal'], test['status']))
        decision = 'unavailable'
        if row['trusted'] and not data.get('visibility'):
            decision = 'correct_delivery' if row['reward']==1 else 'failure_research'
        items.append(dict(trial=eid, base=row['base'], domain=domain, task=row['task'], goal=row['goal'],
                          start=entry['start'], initial=plan['initial_sha256'], feedback=plan['feedback'],
                          condition=data['condition_sha256'], manifest=data['manifest_sha256'], final=row['final'],
                          disposition=decision, strict_chain=row['strict_chain'],
                          valid_after_invalid=correction(data['tests'],row['final'],row['reward']),
                          model_requests=data['model_responses'], tool_calls=data['calls'], executed=data['executed'],
                          received=data['received'], changed_edits=data['changed_edits']))
    by_file = defaultdict(list)
    for r in items:
        if r['disposition']=='correct_delivery':
            by_file[r['final']].append(r['trial'])
    by_group = {}
    for group in sorted({t['group'] for t in trials}):
        group_rows = [r for r in trials if r['group']==group]
        s = stats(group_rows)
        by_group[group] = dict(attempts=len(group_rows), tokens=s['tokens'], seconds=s['seconds'],
                per_output={k:dict(count=s[k],tokens=s['tokens']/s[k] if s[k] else None,
                    seconds=s['seconds']/s[k] if s[k] else None) for k in ('trusted','one','strict_chains')})
    return dict(source=sha(__file__),scope='Review candidates only. Keep entire connected components together. '
                'All trials are development data. No reserved outcomes used. No generalization estimate.',
                rows=items, components=components(tags), delivered_files=len(by_file),
                opposite_results={k:v for k,v in observed.items() if len({x[2] for x in v})>1},
                duplicates=[v for v in by_file.values() if len(v)>1],
                syntax_replay=grammar([x for x in sources.values() if x['block']=='R']),
                production_cost=by_group)


if __name__=='__main__':
    print(json.dumps(report(),indent=2))
