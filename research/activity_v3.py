"""Produce per-condition evidence and cost tables. No reserved outcomes participate."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import FunctionType

from research.activity_selection_v3 import select
from research.activity_mechanisms_v3 import analyze
from research.trajectory_uses import load_training
from scripts.activity_pool_v3 import catalog
from task_families.diagnostics_v3.pool import HOME, ROOT, read, require, sha, query

OLD = ROOT/'experiments/activity-v2/results'


def replay_selection():
    """Run the unchanged E selector against its original population, not later admissions."""
    population = read(HOME/'separation-plan.json')['contracts']
    with TemporaryDirectory() as folder:
        base = Path(folder)
        (base/'gates').mkdir()
        for key in population:
            require(Path(key).name==key, 'Invalid base')
            for suffix in ('-plan.json','.json'):
                name = key+suffix
                (base/'gates'/name).write_bytes((HOME/'gates'/name).read_bytes())
        return FunctionType(select.__code__,dict(select.__globals__,HOME=base))()


def collect():
    old = OLD/'inventory.json'
    parent = read(old)
    inv = dict(schema='activity-inventory-v3', base_inventory=str(old.relative_to(ROOT)), base_sha256=sha(old),
               records=parent['records'], available_tool_trajectories=parent['available_tool_trajectories'],
               exports=[], private_manifests=[])
    choices = read(HOME/'selection.json')
    require(choices['selector_sha256'] == sha(ROOT/'research/activity_selection_v3.py')
            and replay_selection().items() <= choices.items(), 'Policy changed')
    window = read(HOME/'window.json')
    trials = []
    for file in sorted(HOME.glob('*/results.json')):
        group = file.parent.name
        path = HOME/(group+'-plan.json')
        plan = read(path)
        result = read(file)
        require(plan['window_sha256'] == sha(HOME/'window.json') and len(result['started']) == len(result['rows'])
                <= len(plan['episodes']) == plan['maximum_starts'], 'Unaccounted starts')
        for index, (r, started, expected) in enumerate(zip(result['rows'], result['started'], plan['episodes'])):
            eid, h, outcome = r['trial_id'], r['manifest_sha256'], r['outcome']
            require(eid == started['episode_id'] == expected['trial_id'] and r['task_id'] == expected['task_id']
                    and r['base_task_id'] == expected['base_task_id'] and r['arm'] == expected['feedback']
                    and r['resources']['tokens'] == started['reported_tokens'] and outcome['reward'] == started['reward']
                    and r['goal'] == expected['goal'], 'Trial mismatch')
            if group == 'E':
                policy = choices['order'][index]
                require(r['selection_policy'] == policy and r['base_task_id'] == choices['choices'][policy][index//3],
                        'Selection mismatch')
            manifest = file.parent/'exchange'/eid/'manifest.json'
            if r.get('visibility'):
                require(not manifest.exists() and r['visibility'].startswith('private_exchange_'), 'Privacy mismatch')
                inv['private_manifests'].append(dict(trial=eid, sha256=h, reason=r['visibility']))
            else:
                record, = load_training(manifest, h)
                require(record['task_id'] == r['task_id'], 'Wrong exchange')
                inv['exports'].append(dict(manifest=str(manifest.relative_to(ROOT)), sha256=h, records=1))
            jobs = r['grade_audit']
            require(len(jobs) == len(r['tests']) + int(outcome['submitted']), 'Unreviewed grades')
            for test, job in zip(r['tests'], jobs):
                require(test['sha256'] == job['source_sha256'] and job['evaluation_role'] == 'public'
                        and job['category'] == test['category'], 'Wrong public feedback')
            if outcome['submitted']:
                require(jobs[-1]['source_sha256'] == r['final_sha256'] and jobs[-1]['evaluation_role'] == 'terminal'
                        and jobs[-1]['reward'] == outcome['reward'], 'Wrong terminal binding')
            trusted = bool(outcome['submitted'] and outcome['reward'] in (0, 1)
                           and jobs[-1]['verification_complete'] and r['grade_bound'])
            arm = r.get('selection_policy') or r.get('start_condition') or r['arm']
            if group == 'D':
                arm += '/' + r['arm']
            if group == 'R':
                arm = r['goal']+'/'+('grouped' if r['task_id'].endswith('_grouped_v2') else 'strict')
            if group == 'S':
                arm = r['goal']+'/'+arm
            trials.append(dict(trial=eid, task=r['task_id'], base=r['base_task_id'], group=group,
                  arm=arm, goal=r['goal'], audited=1, submitted=int(outcome['submitted']),
                  valid=int(outcome['valid_submission']), trusted=int(trusted), reward=outcome['reward'],
                  first_test=r['first_test'], final_public=r['final_public'], final=r['final_sha256'],
                  uses=r['uses'], tests=len(r['tests']), invalid=sum(t['status']=='INVALID' for t in r['tests']),
                  verified_tests=sum(j['verification_complete'] for j in jobs if j['evaluation_role']=='public'),
                  tokens=r['resources']['tokens'], seconds=r['execution_seconds'],
                  compile_seconds=sum(j.get('compile_seconds', 0) for j in jobs),
                  simulation_seconds=sum(j.get('simulation_seconds', 0) for j in jobs)))
    require(len(trials) == len({r['trial'] for r in trials}) <= window['max_starts'], 'Duplicate trial or limit')
    inv.update(new_model_trials=len(trials), new_complete_exchange_records=len(inv['exports']))
    inv['records'] += len(trials)
    inv['available_tool_trajectories'] += len(inv['exports'])
    return inv, trials


def stats(items):
    return dict(starts=len(items), one=sum(r['reward']==1 for r in items), zero=sum(r['reward']==0 for r in items),
                null=sum(r['reward'] is None for r in items),
                **{k:sum(r[k] for r in items) for k in ('submitted','valid','trusted','audited','tokens','seconds',
                   'tests','verified_tests','invalid','compile_seconds','simulation_seconds')},
                strict_chains=sum(r.get('strict_chain') is True for r in items),
                trace_detail_unavailable=sum(r.get('strict_chain') is None for r in items),
                final_files=len({r['final'] for r in items if r['submitted']}),
                uses=Counter(v for r in items for v in r['uses']))


def report(out):
    inv, rows = collect()
    with (OLD/'tasks.csv').open() as f:
        table = list(csv.DictReader(f))
    entries = list(catalog())
    for row in entries:
        forms = {'sva_replay':'receiver_assertion','readback_replay':'scoreboard_completion'}
        if row['verification'] in forms and not any(t['task']==row['base'] for t in table):
            table.append(dict(task=row['base'], family=row['domain'], base_form=forms[row['verification']],
                              records=0, pool_open=False))
    require(set(r['base'] for r in rows) <= {t['task'] for t in table}, 'Missing base')
    for t in table:
        items = [r for r in rows if r['base'] == t['task']]
        counts = stats(items)
        t.update(prior_records=int(t['records']), records=int(t['records'])+len(items), new=len(items),
                 trials=' '.join(r['trial'] for r in items),
                 **{k:counts[k] for k in ('one','zero','null','submitted','valid','trusted','audited','tokens','seconds')})
    evidence = analyze()
    by_id = {r['trial']:r for r in evidence}
    for row in rows:
        data = by_id[row['trial']]
        row.update(strict_chain=data.get('strict_chain'), repeated_tests=data.get('repeated_tests'))
    groups = {g+'/'+a:stats([r for r in rows if (r['group'], r['arm']) == (g,a)])
              for g,a in sorted({(r['group'], r['arm']) for r in rows})}
    summary = dict(total=stats(rows), groups=groups, rows=rows, measured=sum(t['records']>0 for t in table),
                   diagnostics=Counter(x['status'] for x in query()), entries=len(entries), compact=len(list(catalog(compact=True))),
                   scope='Per-episode time includes independent evaluation. EDA columns cover public and terminal only. '
                         'Keep siblings and their parent objects together. Audit includes privately retained episodes.')
    out = Path(out)
    out.mkdir(parents=True)
    for name, item in [('inventory',inv), ('trials',summary), ('mechanisms',evidence)]:
        (out/(name+'.json')).write_text(json.dumps(item, indent=2)+'\n')
    for entry in entries:
        entry['syntax_alternative'] = entry.get('grouped_profile', {}).get('task_id','')
        entry['current_trials'] = ' '.join(r['trial'] for r in rows if r['task'] in
                                           (entry['task_id'],entry['syntax_alternative']))
    fields = 'base domain goal start file objective_group verification runtime gate task_id syntax_alternative current_trials'.split()
    for name, data, keys in [('tasks',table,list(table[0])),('activities',entries,fields)]:
        with (out/(name+'.csv')).open('w') as f:
            writer = csv.DictWriter(f, fieldnames=keys, extrasaction='ignore', lineterminator='\n')
            writer.writeheader()
            writer.writerows(data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    report(parser.parse_args().out)
