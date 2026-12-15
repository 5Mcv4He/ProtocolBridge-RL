"""Derive per-condition observations without consulting reserved outcomes."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from research.evaluation_inventory import read
from research.trajectory_uses import load_training, sha

BASE = Path('experiments/rollout-calibration-v1')
ROOT = BASE.with_name('rollout-calibration-v2')


def require(test, message):
    if not test:
        raise ValueError(message)


def behavior(r):
    outcome = r['outcome']
    edits = [a for a in r['actions'] if a['tool']=='edit' and a.get('sha256')]
    tests = r['tests']
    final = r['final_sha256']
    last = tests[-1] if tests else {}
    delivered = any(t['status']=='PASS' and t['sha256']==final for t in tests)
    require(bool(final)==outcome['submitted'], 'Unmatched submission')
    post = [t for t in tests if t['sha256']==final and t['action']>(edits[-1]['index'] if edits else 0)]
    trusted = r['grade_bound']
    success = trusted and outcome['reward']==1
    # Receipt, not a transport write, is needed to attribute exposure.
    after_failure = [t for t in tests if t['status']=='FAIL' and t['received'] and
                     any(a['index']>t['action'] and a['sha256']!=t['sha256'] for a in edits)]
    verified_chain = any(f['action'] < a['index'] < t['action'] and
                         f['sha256'] != final == a['sha256'] and t['received'] and t['status']=='PASS'
                         for f in after_failure for a in edits for t in post)
    return dict(verified_repair_chain=success and verified_chain, last_public=last.get('status'), any_pass=any(t['status']=='PASS' for t in tests),
                pass_lost=last.get('status')=='PASS' and not final,
                delivered_pass=delivered, rechecked=any(t['status']=='PASS' for t in post),
                submitted_untested=bool(final) and not any(t['sha256']==final for t in tests),
                first_edit_delivered=bool(edits) and edits[0]['sha256']==final,
                exposed_failure_then_edit=bool(after_failure),
                review_fix=success and bool(after_failure),
                regression='public_pass_to_fail' in r['uses'],
                known_failure='known_fail_at_submit' in r['uses'])


def summarize(rows):
    rewards = Counter(x['reward'] for x in rows)
    n = len(rows)
    cost = sum(x['tokens'] for x in rows)
    s = dict(actual=n, one=rewards[1], zero=rewards[0], null=rewards[None],
             tokens=cost, seconds=round(sum(x['seconds'] for x in rows),2),
             no_submit=sum(not x['submitted'] for x in rows),
             distinct_successes=len({x['final'] for x in rows if x['trusted'] and x['reward']==1}),
             distinct_files=len({x['final'] for x in rows if x['final']}))
    for k in ('submitted','valid','audited','trusted','any_pass','pass_lost','delivered_pass',
              'submitted_untested','known_failure','rechecked','verified_repair_chain','regression','review_fix','calls'):
        s[k] = sum(x[k] for x in rows)
    s['tokens_per_trusted'] = round(cost/s['trusted']) if s['trusted'] else None
    s['tokens_per_verified_chain'] = round(cost/s['verified_repair_chain']) if s['verified_repair_chain'] else None
    for key, den in [('one',n),('valid',n),('audited',n),('trusted',n),('one_given_trusted',s['trusted'])]:
        s[key+'_rate'] = round(s[key.split('_given')[0]]/den,4) if den else None
    return s


def records(waves):
    prior = BASE/'full-sink/inventory.json'
    ids = set()
    pool = read(ROOT/'pool-v12.json')
    starters = {x['task_id']:x['initial_sha256'] for x in pool['tasks']+pool['withheld']}
    for wave in waves:
        folder = ROOT/wave
        path = folder/'inventory.json'
        inventory = read(path)
        require(inventory['base_inventory']==str(prior) and inventory['base_sha256']==sha(prior),
                'Inventory predecessor mismatch')
        summary = read(folder/'summary.json')
        require(len(summary['rows'])==inventory['new_complete_exchange_records']==len(inventory['exports']),
                'Unreconciled audit counts')
        require(read(prior)['records']+inventory['new_model_trials']==inventory['records'], 'Inventory drift')
        prior = path
        manifests = {x['manifest']:x['sha256'] for x in inventory['exports']}
        for r in summary['rows']:
            eid = r['trial_id']
            require(eid not in ids, 'Duplicate trial')
            ids.add(eid)
            manifest = folder/'exchange'/eid/'manifest.json'
            require(manifests[str(manifest)]==r['manifest_sha256'], 'Unbound export')
            row, = load_training(manifest,r['manifest_sha256'])
            outcome = r['outcome']
            require(row['episode_id']==r['episode_id'] and row['outcome']==outcome and
                    row['audit']['accepted'] and row['resources']['tokens']==r['resources']['tokens'],
                    'Export differs')
            plan = read(ROOT/(r['block']+'-plan.json'))
            spec, = [x for x in plan['episodes'] if x.get('trial_id',x.get('episode_id'))==eid]
            require(spec['task_id']==r['task_id'] and spec.get('frozen_plan_sha256',spec.get('plan_sha256'))==
                    row['versions']['plan_sha256'], 'Plan binding differs')
            base = spec.get('base_task_id',r['base_task_id'])
            require(not r['grade_bound'] or (outcome['reward'] in (0,1) and outcome['valid_submission']),
                    'Inconsistent grade')
            cond = r['condition']
            yield dict(block=r['block'], trial=eid,base=base,task=r['task_id'],condition=r['condition_sha256'],
                       arm=spec.get('arm'),wave=wave,final=r['final_sha256'],first_test=r['first_test'],
                       initial=spec.get('initial_sha256', starters.get(base)), profile=cond['profile'],
                       material=spec.get('condition','base'), origin=spec.get('origin'),
                       changed_edits=r['changed_edits'], tested_sources=len({t['sha256'] for t in r['tests']}),
                       rejected=r['calls']-r['executed'], manifest=r['manifest_sha256'],
                       max_tests=cond['max_tests'], max_actions=cond['max_actions'],
                       max_output=cond['max_output_tokens'], max_requests=cond['max_requests'],
                       first_edit_tested=r['first_edited_source_tested'],
                       final_public='|'.join(r['final_public']) if r['final_public'] else None,
                       failure_categories='|'.join(t['category'] or 'unknown' for t in r['tests'] if t['status']=='FAIL'),
                       executed=r['executed'], grade_exception='header-review' if eid=='rc2-l1-02' else None,
                       category=outcome['category'],submitted=outcome['submitted'],valid=outcome['valid_submission'],
                       audited=True,trusted=r['grade_bound'],reward=outcome['reward'],calls=r['calls'],
                       tests=len(r['tests']),remaining=r['remaining_tests'],received=r['received'],
                       edits=r['resources']['edits'],tokens=r['resources']['tokens'],
                       seconds=round(r['execution_seconds'],3),**behavior(r))


def write_table(path, rows):
    with path.open('w',newline='') as f:
        table=csv.DictWriter(f, fieldnames=list(rows[0]),lineterminator="\n")
        table.writeheader()
        table.writerows(rows)


def build(waves, out):
    trials = list(records(waves))
    with (BASE/'results/tasks.csv').open() as f:
        tasks = list(csv.DictReader(f))
    require({x['base'] for x in trials} <= {x['task_id'] for x in tasks},'Unknown base')
    pool = read(ROOT/'pool-v12.json')
    states = {t['task_id']:t['status'] for t in pool['tasks']+pool['withheld']}
    require(set(states)=={t['task_id'] for t in tasks if t['group'] in ('original_pool','pool_increment')},
            'Inventory mismatch')
    result = []
    for task in tasks:
        subset = [x for x in trials if x['base']==task['task_id']]
        status = task['status']
        current = states.get(task['task_id'], 'native_exercised' if subset else status)
        result.append(dict(current=current,group=task['group'],template=task['initial_sha256'],
                           historical_one=task['historical_one'],historical_zero=task['historical_zero'],
                           historical_null=task['historical_null'],v1_audited=task['audited'],
                           v1_trusted=task['trustworthy'],v1_valid=task['valid_audited'],
                           v1_tokens=task['tokens'],v1_execution_s=task['execution_s'],
                           cumulative_records=int(task['historical_records'])+int(task['new'])+len(subset),
                           task_id=task['task_id'], family=task['family'], form=task['base_form'],
                           capabilities=task['capabilities'],v1_status=status,
                           historical=int(task['historical_records']),v1=int(task['new']),
                           v1_one=task['one'],v1_zero=task['zero'],v1_null=task['null'],
                           v2_conditions=len({x['condition'] for x in subset}), **summarize(subset)))
    conditions=defaultdict(list)
    for trial in trials:
        conditions[(trial['task'],trial['arm'],trial['condition'])].append(trial)
    strata=[dict(task=task,arm=arm,condition=digest,**summarize(group))
            for (task,arm,digest),group in conditions.items()]
    out.mkdir(parents=True, exist_ok=True)
    for name,rows in [('tasks',result),('trials',trials),('conditions',strata)]:
        write_table(out/(name+'.csv'),rows)
    from research.calibration_costs import estimate
    costs = estimate(ROOT, waves)
    require(set(costs['episodes'])=={x['trial'] for x in trials}, 'Missing cost record')
    (out/'costs.json').write_text(json.dumps(costs,indent=2)+'\n')
    counts = dict(ever_measured=sum(bool(x['cumulative_records']) for x in result),
                  states=dict(Counter(x['current'] for x in result)), waves=waves,identities=len(result),measured=sum(bool(t['actual']) for t in result),
                  first_measured=sum(bool(t['actual']) and not (t['historical'] or t['v1']) for t in result),
                  reviewed=summarize(trials))
    (out/'totals.json').write_text(json.dumps(counts,indent=2)+'\n')
    return counts


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('waves',nargs='+')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    print(build(args.waves,args.out))
