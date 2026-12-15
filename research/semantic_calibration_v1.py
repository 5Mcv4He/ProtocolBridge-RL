"""Rebuild condition counts using only released training projections and grade receipts."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

from research.rollout_round2 import behavior, require, summarize, read, sha, load_training
from research.rollout_census import summarize as census

ROOT = Path('experiments/semantic-calibration-v1')
BASE = Path('experiments/rollout-calibration-v2')


def check_call(call, action, event):
    """Keep the requested tool even when validation produced no executable action."""
    i = call['action_index']
    require(i == action['index'] == event['action_index']
            and call['model_receipt_confirmed'] == action['received']
            and call['executed'] == action['executed'] == event['executed']
            and event['action'].get('tool') == action['tool'], 'Delivery mismatch')
    if action['tool'] is None:
        obs = event['observation']
        require(not event['executed'] and event['action'] == {} and
                obs.get('status') == 'REJECTED' and obs.get('reason') == 'invalid_action_format',
                'Unexplained missing action')
    else:
        require(call['tool'] == action['tool'], 'Requested tool differs from action')


def trials(waves):
    predecessor = BASE/'transplant/inventory.json'
    seen = set()
    for wave in waves:
        folder = ROOT/wave
        index = folder/'inventory.json'
        inv, report = read(index), read(folder/'summary.json')
        old = read(predecessor)
        items = report['rows']
        require(sha(predecessor) == inv['base_sha256'] and str(predecessor) == inv['base_inventory'],
                'Unbound predecessor')
        require(report['summary']==census(items) and len(items)==len(inv['exports'])
                ==inv['new_model_trials']==inv['new_complete_exchange_records']
                ==inv['records']-old['records']
                ==inv['available_tool_trajectories']-old['available_tool_trajectories'], 'Inventory drift')
        predecessor = index
        manifests = {x['manifest']:x['sha256'] for x in inv['exports']}
        for r in items:
            key = r['trial_id']
            require(key not in seen and r['episode_id'].endswith(':'+key), 'Duplicate or inconsistent trial')
            seen.add(key)
            manifest = folder/'exchange'/key/'manifest.json'
            require(manifests[str(manifest)]==r['manifest_sha256'], 'Unbound export')
            raw, = load_training(manifest,r['manifest_sha256'])
            plan = read(ROOT/(r['block']+'-plan.json'))
            episode, = [e for e in plan['episodes'] if e['trial_id']==key]
            resources = r['resources']
            outcome = r['outcome']
            task = r['task_id']
            require(plan['window_sha256']==sha(ROOT/'window.json')
                    and episode['task_id']==task==raw['task_id'] and raw['episode_id']==r['episode_id']
                    and raw['audit']['accepted'] and raw['resources']==resources
                    and raw['outcome']==outcome and episode['frozen_plan_sha256']==raw['versions']['plan_sha256']
                    and (episode['prompt'] == raw['initial_prompt'] if 'prompt' in episode else
                    raw['initial_prompt'] in plan['prompts'].values()), 'Frozen trial differs')
            require(len(raw['native_calls'])==len(raw['tool_events'])==len(r['actions'])==r['calls'],
                    'Missing model actions')
            for i, (call, action, event) in enumerate(zip(raw['native_calls'],r['actions'],raw['tool_events']),1):
                require(i == call['action_index'], 'Nonsequential action')
                check_call(call, action, event)
            require(sum(a['executed'] for a in r['actions']) == r['executed'] and
                    sum(a['received'] for a in r['actions']) == r['received'], 'Wrong operation counts')
            expect_tests = [dict(action=a['index'],sha256=a['sha256'],status=a['status'],
                                 category=a['category'],received=a['received'])
                            for a in r['actions'] if a['tool']=='test' and a['executed']]
            require(len(expect_tests)==len(r['tests']) and all(
                all(t[k]==v for k,v in expected.items()) for expected,t in zip(expect_tests,r['tests'])),
                'Inconsistent public history')
            require((raw['final_submission'] or {}).get('sha256')==r['final_sha256'] and
                    raw['task_inputs']['initial_artifact']['sha256']==episode['initial_sha256'] and
                    raw['task_inputs']['spec']['sha256']==episode['spec_sha256'],
                    'Wrong initial or final material')
            observations = {e['action_index']:e for e in raw['tool_events']}
            for a in r['actions']:
                event = observations[a['index']]
                obs = event['observation']
                require((obs.get('status'), obs.get('category'))==(a['status'],a['category'])
                        and ('sha256' not in a or a['sha256']==obs['source_sha256']),
                        'Feedback or candidate differs')
            require(not r['grade_bound'] or (outcome['reward'] in (0,1) and outcome['valid_submission']),
                    'Unsupported binary verdict')
            condition = task+('-'+episode['arm'] if episode.get('arm') else '')
            costs = r.get('observed_grade_costs',[])
            yield dict(trial=key,base=episode.get('base_task_id',task),condition=condition,
                       edits=resources['edits'],first_edit_tested=r['first_edited_source_tested'],
                       tests=len(r['tests']),first_test=r['first_test'],final=r['final_sha256'],
                       category=outcome['category'],submitted=outcome['submitted'],valid=outcome['valid_submission'],
                       audited=True,trusted=r['grade_bound'],reward=outcome['reward'],calls=r['calls'],
                       tokens=resources['tokens'],seconds=round(r['execution_seconds'],3),
                       model_step_seconds=resources['model_step_wall_seconds'],
                       compile_seconds=sum(x.get('compile_seconds') or 0 for x in costs),
                       simulation_seconds=sum(x.get('simulation_seconds') or 0 for x in costs),
                       compiles=sum(x.get('compile_attempts',0) for x in costs),
                       executed=r['executed'],received=r['received'],**behavior(r))


def write_csv(path, rows):
    with path.open('x',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def build(destination,waves):
    items = list(trials(waves))
    counts, conditions = defaultdict(list), defaultdict(list)
    for r in items:
        counts[r['base']].append(r)
        conditions[r['condition']].append(r)
    with (BASE/'results/tasks.csv').open() as source:
        tasks = list(csv.DictReader(source))
    require(set(counts) <= {t['task_id'] for t in tasks}, 'Unmapped condition')
    pool = read(ROOT/'pool-v13.json') if (ROOT/'pool-v13.json').exists() else read(BASE/'pool-v12.json')
    live = {t['task_id'] for t in pool['tasks']}
    rows = []
    for task in tasks:
        key = task['task_id']
        batch = counts[key]
        vals = summarize(batch)
        row = dict(task=key, family=task['family'], form=task['form'],prior_status=task['current'],
                   generated_open=key in live,prior_records=task['cumulative_records'],
                   records=int(task['cumulative_records'])+len(batch))
        row.update({k:vals[k] for k in ['actual','audited','one','zero','null','submitted','trusted','tokens']})
        rows.append(row)
    inv = read(ROOT/waves[-1]/'inventory.json')
    require(sum(x['records'] for x in rows)==inv['records'], 'Base counts drift')
    totals = dict(scope='New starts only. No comparison across heterogeneous tasks. No reserved outcomes.',
                  project_records=inv['records'],project_audited=inv['available_tool_trajectories'],
                  measured_bases=sum(x['records']>0 for x in rows),pool=pool['count'],
                  new=summarize(items),conditions={k:summarize(v) for k,v in conditions.items()})
    destination.mkdir(parents=True,exist_ok=False)
    write_csv(destination/'trials.csv',items)
    write_csv(destination/'tasks.csv',rows)
    (destination/'totals.json').write_text(json.dumps(totals,indent=2)+'\n')
    return totals


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('destination',type=Path)
    p.add_argument('waves',nargs='+')
    args = p.parse_args()
    print(build(args.destination,args.waves)['new'])
