"""Cumulative rollouts and role-separated cost accounting from the public releases."""
import argparse
import csv
import json
from pathlib import Path

from research.activity_v3 import stats
from research.activity_mechanisms_v3 import chain
from research.trajectory_uses import load_training
from scripts.activity_pool_v4 import catalog
from scripts.timing_conditions_v4 import HOME, ROOT, require, read, sha

PRIOR = HOME.parent/'activity-v3/results'


def collect():
    parent = PRIOR/'inventory.json'
    old = read(parent)
    inv = dict(schema='activity-inventory-v4',base_inventory=str(parent.relative_to(ROOT)),base_sha256=sha(parent),
               exports=[],private_manifests=[])
    rows = []
    evidence = []
    window = read(HOME/'window.json')
    for file in sorted(HOME.glob('*/results.json')):
        group = file.parent.name
        plan = read(HOME/(group+'-plan.json'))
        result = read(file)
        require(plan['window_sha256']==sha(HOME/'window.json') and len(result['rows'])==len(result['started'])
                <=len(plan['episodes'])==plan['maximum_starts'],'Unaccounted starts')
        for item,start,design in zip(result['rows'],result['started'],plan['episodes']):
            eid = item['trial_id']
            folder = file.parent/'exchange'/eid
            manifest = folder/'manifest.json'
            h = item['manifest_sha256']
            data, = load_training(manifest,h)
            require(eid==design['trial_id']==start['episode_id'] and eid.startswith('av4-'+group.lower()+'-')
                    and design['frozen_plan_sha256']==data['versions']['plan_sha256']
                    and item['task_id']==design['task_id']==data['task_id']
                    and item['base_task_id']==design['base_task_id'] and item['arm']==design['feedback']
                    and item['outcome']==data['outcome'] and item['resources']==data['resources']
                    and item['resources']['tokens']==start['reported_tokens'],'Unbound rollout')
            for name,digest in read(manifest)['files'].items():
                path = (folder/name).resolve()
                require(folder in path.parents and sha(path)==digest,'Changed release')
            inv['exports'].append(dict(manifest=str(manifest.relative_to(ROOT)),sha256=h,records=1))
            out = item['outcome']
            jobs = item['grade_audit']
            tests = item['tests']
            require(len(jobs)==len(tests)+int(out['submitted']) and out['reward']==start['reward']
                    and out['submitted']==start['submitted'],'Incomplete grades')
            review = chain(item,folder,{})
            evidence.append(review)
            if out['submitted']:
                require(jobs[-1]['source_sha256']==item['final_sha256']==data['final_submission']['sha256']
                        and jobs[-1]['evaluation_role']=='terminal' and jobs[-1]['reward']==out['reward']
                        and jobs[-1]['category']==out['category'],'Wrong terminal')
            trusted = out['submitted'] and out['reward'] in (0,1) and jobs[-1]['verification_complete'] and item['grade_bound']
            rows.append(dict(trial=eid,task=item['task_id'],base=item['base_task_id'],group=group,
                        arm=item['arm'],start=item['start_condition'],runner=design['runner'],goal=item['goal'],
                        audited=1,submitted=int(out['submitted']),valid=int(out['valid_submission']),trusted=int(trusted),
                        reward=out['reward'],first_test=item['first_test'],final_public=item['final_public'],
                        final=item['final_sha256'],uses=item['uses'],tests=len(tests),
                        invalid=sum(x['status']=='INVALID' for x in tests),
                        verified_tests=sum(j['verification_complete'] for j in jobs if j['evaluation_role']=='public'),
                        tokens=start['reported_tokens'],seconds=start['execution_seconds'],
                        compile_seconds=sum(j.get('compile_seconds',0) for j in jobs),
                        simulation_seconds=sum(j.get('simulation_seconds',0) for j in jobs),
                        pt_seconds=sum(j.get('pt_seconds',0) for j in jobs),
                        strict_chain=review['strict_chain'],repeated_tests=review['repeated_tests']))
    require(len(rows)==len({r['trial'] for r in rows})<=window['max_starts'],'Invalid start count')
    inv.update(records=old['records']+len(rows),available_tool_trajectories=old['available_tool_trajectories']+len(rows),
               new_model_trials=len(rows),new_complete_exchange_records=len(rows))
    return inv,rows,evidence


def aggregate(items):
    return dict(stats(items),pt_seconds=sum(x['pt_seconds'] for x in items),
                successful_files=len({x['final'] for x in items if x['trusted'] and x['reward']==1}))


def report(out):
    inv,rows,review = collect()
    entries = list(catalog())
    with (PRIOR/'tasks.csv').open() as f:
        table = list(csv.DictReader(f))
    for r in entries:
        if r['verification']=='dc_pt_path_delta' and not any(x['task']==r['base'] for x in table):
            table.append(dict(task=r['base'],family='timing',base_form='io_constraints',pool_open=False,records=0))
    require(set(x['base'] for x in rows)<={x['task'] for x in table},'Unknown base')
    for t in table:
        items = [x for x in rows if x['base']==t['task']]
        counts = aggregate(items)
        t.update(prior_records=int(t['records']),records=int(t['records'])+len(items),new=len(items),
                 trials=' '.join(r['trial'] for r in items),activity_open=any(r['base']==t['task'] for r in entries),
                 **{k:counts[k] for k in ('one','zero','null','submitted','valid','trusted','audited','tokens','seconds')})
    summary = dict(total=aggregate(rows),groups={g:aggregate([r for r in rows if r['group']==g])
                   for g in sorted({r['group'] for r in rows})},rows=rows,measured=sum(t['records']>0 for t in table),
                   bases=len(table),entries=len(entries),compact=len(list(catalog(compact=True))),
                   scope='public + terminal tools only, whole episode wall including independent evaluation. '
                         'pool_open covers generated RTL only. Co-assign parent tasks, faults and derivative starts.')
    out = Path(out)
    out.mkdir(parents=True)
    for name,data in [('inventory',inv),('trials',summary),('mechanisms',review)]:
        (out/(name+'.json')).write_text(json.dumps(data,indent=2)+'\n')
    for entry in entries:
        entry['syntax_alternative'] = entry.get('grouped_profile',{}).get('task_id','')
        entry['profiles'] = ' '.join(x['runtime'] for x in entry['alternatives'])
        entry['current_trials'] = ' '.join(r['trial'] for r in rows if r['task'] in
                                           (entry['task_id'],entry['syntax_alternative']))
    fields = 'base domain goal start file objective_group verification runtime gate task_id syntax_alternative profiles current_trials'
    for name,data,keys in [('tasks',table,list(table[0])),('activities',entries,fields.split())]:
        with (out/(name+'.csv')).open('w') as f:
            writer = csv.DictWriter(f,fieldnames=keys,extrasaction='ignore',lineterminator='\n')
            writer.writeheader()
            writer.writerows(data)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    report(cli.parse_args().output)
