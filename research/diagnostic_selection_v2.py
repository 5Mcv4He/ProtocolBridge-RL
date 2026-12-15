"""One slot per domain. Counterfactual baskets never get counterfactual rewards."""
import csv
import json

from task_families.diagnostics_v2.pool import HOME, OLD, query, read, sha


def choose():
    catalog=OLD/'results/tasks.csv'
    block=HOME/'F/results.json'
    with catalog.open() as f:
        unmeasured={r['task'] for r in csv.DictReader(f) if int(r['records'])==0}
    trial=read(block)['rows']
    regression=any('public_pass_to_fail' in r['uses'] and r['goal']=='shortest_exchange' for r in trial)
    collisions=set()
    for row in trial:
        if row['goal']=='isolate' and any(t['received'] and t['status']=='FAIL' for t in row['tests']):
            collisions.add(next(query(base=row['base_task_id']))['domain'])
    features=[]
    for x in query(status='qualified'):
        gate=HOME/'gates'/(x['base']+'.json')
        if not gate.is_file():
            continue
        jobs=read(gate)['fixed']['jobs']
        samples=[j['simulation_seconds'] for j in jobs if j['goal']==x['goal']]
        # A count of independently named failure mechanisms, not a difficulty estimate.
        target=(x['domain'] in collisions and x['goal']=='isolate' or
                regression and x['goal']=='shortest_exchange')
        features.append(dict(base=x['base'],domain=x['domain'],goal=x['goal'],gate=x['gate'],
                             mean_control_simulation_seconds=sum(samples)/len(samples),
                             mechanisms=len(x['required_faults']),unmeasured=x['base'] in unmeasured,
                             prior_failure=target))
    def key(x,policy):
        cost=x['mean_control_simulation_seconds']
        coverage=(not x['unmeasured'],-x['mechanisms'])
        return {'coverage':coverage,'cost':(cost,),
                'failure':(not x['prior_failure'],-x['mechanisms']),
                'combined':(not x['prior_failure'],*coverage,cost)}[policy]+(x['base'],x['goal'])
    choices={}
    for policy in ('coverage','cost','failure','combined'):
        chosen=[]
        for domain in ('ahb','apb','fifo'):
            item=min((x for x in features if x['domain']==domain),key=lambda x:key(x,policy))
            chosen.append([item['base'],item['goal']])
        choices[policy]=chosen
    return dict(script_sha256=sha(__file__),feedback_block=sha(block),catalog=sha(catalog),
                scope='Three slots. Execute combined only. Control sim time excludes compilation and model.',
                features=features,choices=choices)


if __name__=='__main__':
    print(json.dumps(choose(),indent=2))
