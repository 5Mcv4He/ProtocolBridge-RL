"""Link admitted starts to the actual v1–v3 studies. No pooling of reward across conditions."""
from collections import Counter
from pathlib import Path
import json

from scripts.activity_pool_v3 import catalog
from task_families.diagnostics_v3.pool import HOME, ROOT, read, sha, require


def report():
    inventory = list(catalog())
    paths = [HOME.parent/f'activity-v{i}/results/trials.json' for i in range(1,4)]
    data = [r for f in paths for r in read(f)['rows']]
    roles = HOME/'coverage-after.json'
    projection = read(roles)
    rows = {}
    lineage = read(HOME/'sequence-sdk-plan.json')
    origins = {k['trial']:k['initial'] for k in read(HOME/'results/review.json')['rows']}
    for item in inventory:
        key = item['task_id']
        alt = item.get('grouped_profile',{}).get('task_id')
        active = [r for r in data if r['task']==key or alt and r['task']==alt]
        require(all(r['base']==item['base'] for r in active),'Changed parent task')
        q = dict(domain=item['domain'],base=item['base'],goal=item['goal'],start=item['start'],
                 trials=[a['trial'] for a in active],gate=item['gate'])
        if item['start']=='trim' or item['start'].startswith('append_'):
            t = read(ROOT/'tasks'/key/'task.json')
            orig = t.get('origin')
            if not orig:
                label = item['start'][len('append_'):]
                require(label in lineage['order'],'Unknown start')
                orig, = [e['selected'] for e in read(HOME/'extension-plan.json')['groups']
                         if ('collision' if e['effect'][1]==e['effect'][3] else 'distinct')==label]
            parent, = [r for r in data if r['trial']==orig]
            require(orig in origins and parent['reward']==1 and parent['trusted']
                    and parent['base']==item['base'] and parent['final']==sha(ROOT/'tasks'/key/'workspace/tests.json'),
                    'Missing or modified parent file')
            q.update(parent_trial=orig,initial=parent['final'])
        rows[key] = q
    require(len(rows)==len(inventory),'Duplicate task')
    matches = []
    counted = set()
    for group in projection['groups']:
        targets = {(r['base'],r['goal']) for r in group['items'] if r['status']=='qualified'}
        keys = [k for k,r in rows.items() if r['start']=='original' and (r['base'],r['goal']) in targets]
        require(len(keys)==len(targets)>0 and not counted.intersection(keys),'Invalid equivalence group')
        counted.update(keys)
        matches.append(dict(domain=group['signature'][0],objective=group['goal'],qualified=keys,
                            measured=[k for k in keys if rows[k]['trials']]))
    observed = [k for k,x in rows.items() if x['trials']]
    require(len(counted)==read(paths[-1])['diagnostics']['qualified'],'Missing diagnostic')
    return dict(scope='Exact activity ID or listed alternate grammar only, across activity-v1 through v3. '
                      'No credit from parent RTL or other starts. Historical run conditions remain separate.',
                sources={str(f.relative_to(ROOT)):sha(f) for f in [*paths,roles,Path(__file__).resolve()]},
                activities=len(rows),measured=len(observed),diagnostic_ids=len(counted),
                measured_diagnostic_ids=len(counted.intersection(observed)),groups=len(matches),
                measured_groups=sum(bool(r['measured']) for r in matches),
                unmeasured_groups=Counter(r['domain'] for r in matches if not r['measured']),
                projection=matches,by_task=rows)


if __name__=='__main__':
    print(json.dumps(report(),indent=2))
