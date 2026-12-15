"""Prioritize unexplored obligations with explicit public-file shortcuts. Never start inference."""
from collections import Counter, defaultdict
import json
from pathlib import Path

from research.diagnostic_reuse_v3 import (
    COVERAGE, HOME, OBJECTS, PLAN, REPORT, ROOT, design, measure, read, require, sha, shift, study,
)


def select(candidates):
    """Alternate available domains. Prefer new parents, then objectives with no known shortcut."""
    picked, used, result = set(), Counter(), []
    while candidates:
        def rank(item):
            sibling = item['base'] in picked
            return (used[item['domain']], sibling, bool(item['matches']), item['observed_parent'],
                    -len(item['failures']), item['task'])
        next_item = min(candidates, key=rank)
        picked.add(next_item['base'])
        used[next_item['domain']] += 1
        result.append(next_item)
        candidates = [r for r in candidates if r['group']!=next_item['group']]
    return result


def report():
    x = read(COVERAGE)
    require(design()==read(PLAN) and read(REPORT)['plan']==sha(PLAN),'Changed replay plan')
    table, _ = study()
    sampled = {k for g in x['projection'] for k in g['qualified']}
    tasks = x['by_task']
    objects = {c['task_id']:c for c in read(OBJECTS)}
    files = defaultdict(dict)
    observed = set()
    for i in range(1,4):
        directory = HOME.parent/f'activity-v{i}'
        for t in read(directory/'results/trials.json')['rows']:
            if t['task'] not in sampled:
                continue
            observed.add(t['base'])
            if not t['trusted'] or t['trial'] in table['missing']:
                continue
            path = directory/t['group']/'exchange'/t['trial']/'artifacts'/(t['final']+'.txt')
            require(sha(path)==t['final'],'Missing file')
            files[tasks[t['task']]['domain']].setdefault(t['final'],(t,path.read_bytes()))
    candidates = []
    for i,group in enumerate(x['projection']):
        if group['measured']:
            continue
        for task in group['qualified']:
            info = tasks[task]
            base = info['base']
            target = objects[base]
            matches, failures = [], []
            rejected = 0
            # Also try different objectives and same-parent files. Count a file once per target.
            for t,raw in files[info['domain']].values():
                moved = raw if info['domain']=='fifo' else shift(raw,objects[t['base']],target)
                for label,buf in [('literal',raw),('shift',moved)]:
                    pred = measure(buf,target,info['goal'])
                    if pred!='invalid' and pred['passed']:
                        matches.append(dict(trial=t['trial'],mode=label,digest=pred['digest']))
                        break
                else:
                    if pred!='invalid' or measure(raw,target,info['goal'])!='invalid':
                        failures.append(t['trial'])
                    else:
                        rejected += 1
            candidates.append(dict(group=i,domain=info['domain'],base=base,task=task,gate=info['gate'],
                                   observed_parent=base in observed,matches=matches,failures=failures,
                                   inapplicable=rejected))
    queue = select(candidates)
    require(len(queue)==x['groups']-x['measured_groups'],'Incomplete queue')
    summary = {}
    for domain in sorted(files):
        rows = [r for r in table['rows'] if r['domain']==domain]
        def count(mode):
            return Counter('invalid' if r[mode]=='invalid' else 'fail' if not r[mode]['passed']
                           else 'same_pass' if r['same_group'] else 'other_pass' for r in rows)
        summary[domain] = dict(pairs=len(rows),trials=len({r['trial'] for r in rows}),
                               unique_files=len(files[domain]),literal=count('literal'),relative=count('relative'))
    return dict(scope='Development queue only. No additional inference, optimizer input, held-out results or '
                      'new grades. Counts by pair use matching objectives on other objects. Queue considers '
                      'distinct final files across all original objectives including same-parent reuse. '
                      'No match means no observed shortcut in this restricted search.',
                source=sha(Path(__file__)),plan=sha(PLAN),controls=sha(REPORT),skipped=table['missing'],
                pairs=summary,queue=queue,aliases=[r for r in candidates if r not in queue])


if __name__=='__main__':
    print(json.dumps(report(),indent=2))
