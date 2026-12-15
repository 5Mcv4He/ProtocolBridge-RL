"""Matched quotas, explicit tie breaks, no hidden evaluations or inferred model prices."""
from task_families.diagnostics_v3.pool import HOME, ROOT, read, require, sha
from task_families.diagnostics_v1.objects import controls


def select():
    source = ROOT/'experiments/activity-v2/F/results.json'
    rows = {r['trial_id']: r for r in read(source)['rows']}
    examples = [rows['av2-f-00'], rows['av2-f-02']]
    targets = []
    for row in examples:
        require(row['goal'] == 'isolate' and row['grade_audit'][0]['category'] == 'insufficient_detection'
                and row['grade_audit'][0]['evaluation_role'] == 'public', 'Missing failure')
        c, = [obj for obj in read(ROOT/'experiments/activity-v1/objects.json') if obj['task_id'] == row['base_task_id']]
        targets.append(set(controls(c)))
    population = {}
    for path in sorted((HOME/'gates').glob('*-plan.json')):
        c = read(path)['contract']
        key = c['task_id']
        receipt = HOME/'gates'/(key+'.json')
        ahb = 'base' in c
        variants = set(controls(c))
        population[key] = dict(
            domain='ahb' if ahb else 'apb', faults=sorted(variants),
            gate=sha(receipt), seconds=read(receipt)['fixed']['wall_seconds'],
            distance=len(variants ^ targets[int(not ahb)]),
            features=sorted(variants | ({'carry'} if ahb and c['size'] > 4096 else set())
                            | ({'small'} if ahb and c['size'] <= 4096 else set())
                            | ({'count'+str(len(c['registers'])), 'wait'+str(c.get('wait_cycles'))} if not ahb else set())))
    choices = {}
    for policy in ('coverage', 'gate_cost', 'past_failure'):
        seen, selected = set(), []
        for domain in ('apb', 'ahb', 'apb', 'ahb'):
            def order(k):
                record = population[k]
                return (dict(coverage=-len(set(record['features'])-seen),
                             gate_cost=record['seconds'], past_failure=record['distance'])[policy], k)
            chosen = min((k for k, v in population.items() if v['domain'] == domain and k not in selected), key=order)
            selected.append(chosen)
            seen.update(population[chosen]['features'])
        choices[policy] = selected
    return dict(population=population, choices=choices, history_sha256=sha(source),
                episodes=[r['trial_id'] for r in examples])
