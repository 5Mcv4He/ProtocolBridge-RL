"""Build per-identity results from reviewed exchanges without reading heldout outcomes."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from research.evaluation_inventory import HISTORY, digest, finite, read
from research.rollout_census import summarize
from research.trajectory_uses import load_training, sha


def plans(root, blocks):
    result = {}
    for block in blocks:
        design = read(root/(block+'-plan.json'))
        if design['window_sha256'] != sha(root/'window.json'):
            raise ValueError('Different sampling window')
        for item in design.get('episodes', [design]):
            key = item.get('episode_id') or item['trial_id']
            if key in result:
                raise ValueError('Repeated launch identity')
            result[key] = dict(block=block, task=item['task_id'],
                               base=item.get('base_task_id',item['task_id']),
                               plan=item.get('plan_sha256') or item['frozen_plan_sha256'])
    return result


def reviewed(root, waves, schedule):
    rows = {}
    parent = HISTORY
    for wave in waves:
        index = root/wave/'inventory.json'
        inventory = read(index)
        upstream = Path(inventory['base_inventory'])
        if parent != upstream or sha(upstream) != inventory['base_sha256']:
            raise ValueError('Broken review chain')
        prior = read(parent)
        for name in ('records','available_tool_trajectories'):
            extra = len(inventory.get('research_only',[])) if name=='records' else 0
            if inventory[name] != prior[name]+len(inventory['exports'])+extra:
                raise ValueError('Inventory totals differ')
        parent = index
        chunk = read(index.parent/'summary.json')
        exports = {x['manifest']:x['sha256'] for x in inventory['exports']}
        if summarize(chunk['rows']) != chunk['summary'] or len(exports)!=len(chunk['rows']):
            raise ValueError('Summary does not match reviewed rows')
        for row in chunk['rows']:
            key = row['trial_id']
            item = schedule[key]
            if (key in rows or item['block'] != row['block'] or item['task'] != row['task_id']
                    or item['base'] != row['base_task_id'] or digest(row['condition'])!=row['condition_sha256']):
                raise ValueError('Duplicate or mismatched trial')
            path = index.parent/'exchange'/key/'manifest.json'
            h = exports[str(path)]
            source, = load_training(path,h)
            if (h != row['manifest_sha256'] or source['versions']['plan_sha256']!=item['plan']
                    or source['episode_id']!=row['episode_id'] or source['task_id']!=item['task']
                    or source['outcome']!=row['outcome'] or source['resources']!=row['resources']
                    or (source.get('final_submission') or {}).get('sha256')!=row['final_sha256']
                    or not source['audit']['accepted']):
                raise ValueError('Outcome or artifact differs from exchange')
            rows[key] = row
    return rows


def results(group):
    totals = summarize(group)
    totals.update(valid=sum(r['outcome']['valid_submission'] is True for r in group),
                  no_submission=sum(not r['outcome']['submitted'] for r in group),
                  infrastructure=sum(bool(r['outcome']['infrastructure']) for r in group),
                  actions=sum(r['resources']['actions'] for r in group),
                  replies=sum(r['model_responses'] for r in group),
                  public_tests=sum(len(r['tests']) for r in group),
                  model_step_s=round(sum(r['resources']['model_step_wall_seconds'] for r in group),3),
                  execution_s=round(sum(r['execution_seconds'] for r in group),3),
                  audit_export_s=round(sum(r['export_seconds'] for r in group),3))
    return totals


def calibration(group):
    if any(not r['grade_bound'] and r['outcome']['submitted'] for r in group):
        return 'review_grading'
    rewards = [r['outcome']['reward'] for r in group if r['grade_bound']]
    if len(rewards)<5:
        return 'insufficient'
    if len(set(rewards))>1:
        return 'mixed'
    return 'all_one' if rewards[0] else 'all_zero'


def finite_sources():
    # The v2 FIFO gate binds the generator and verifier, not every package file.
    # Its dedicated qualification also compares a freshly generated package.
    from environment.artifact_task.dispatch_v12 import graders
    for item in finite():
        gate = read(item['quality_evidence'])
        deps = gate['source_files']
        if not gate['accepted'] or not all(sha(p)==h for p,h in deps.items()):
            raise ValueError('Finite gate or dependency drift')
        if not all(callable(g) for g in graders(item['task_id'])):
            raise ValueError('Missing grader')
        verifier = item['effective_verifier'].replace('.','/')+'.py'
        if verifier not in deps:
            raise ValueError('Unbound effective verifier')
        yield item['task_id'], dict(quality_sha256=sha(item['quality_evidence']),
                                    dependencies_checked=len(deps), verifier_sha256=deps[verifier],
                                    direct_material_hashes=all(item[n] in deps for n in
                                                               ('metadata','initial_artifact','spec')))


def build(root, waves, blocks):
    baseline = read(root/'baseline.json')
    schedule = plans(root, blocks)
    rows = reviewed(root, waves, schedule)
    separate = {}
    for wave in waves:
        for review in read(root/wave/'inventory.json').get('research_only',[]):
            path = Path(review['file'])
            if sha(path)!=review['sha256']:
                raise ValueError('Research review changed')
            observation = read(path)
            key = observation['trial_id']
            if (key in rows or key in separate or observation['plan_sha256']!=schedule[key]['plan']
                    or observation['task_id']!=schedule[key]['task'] or observation['training_exported']
                    or observation['raw_reward'] is not None):
                raise ValueError('Unresolved or duplicate research-only trial')
            separate[key] = observation
    tasks = {}
    finite_check = dict(finite_sources())
    available = {x['task_id'] for x in baseline['tasks']}
    if not all(x['base'] in available for x in schedule.values()):
        raise ValueError('Unknown base identity')
    for t in baseline['tasks']:
        key = t['task_id']
        planned = [k for k,x in schedule.items() if x['base']==key]
        current = [rows[k] for k in planned if k in rows]
        excluded = [k for k in planned if k in separate]
        conditions = defaultdict(list)
        for r in current:
            conditions[r['condition_sha256']].append(r)
        if key in finite_check and finite_check[key]['quality_sha256'] != t['quality_sha256']:
            raise ValueError('Census quality reference drift')
        tasks[key] = dict(finite_source_check=finite_check.get(key), group=t['group'], family=t['family'], form=t['form'],
                          historical=t['historical'], baseline_status=t['status'], planned=planned,
                          reviewed=results(current), research_only=excluded,
                          actual=len(current)+len(excluded), raw_nulls=len(excluded)+sum(
                              r['outcome']['reward'] is None for r in current), conditions=[
                              dict(condition_sha256=c, task_id=g[0]['task_id'],
                                   trials=[x['trial_id'] for x in g], assessment=calibration(g), **results(g))
                              for c,g in conditions.items()])
    final = Counter(r['final_sha256'] for r in rows.values() if r['final_sha256'])
    return dict(schema='rollout-calibration-map-v1', baseline_sha256=sha(root/'baseline.json'),
                scope='Reviewed rows only. Unreconciled plan slots never imply a launch. No pooling for difficulty.',
                waves=waves, blocks=blocks, planned=len(schedule),
                unreconciled=sorted(set(schedule)-set(rows)-set(separate)),
                research_only=list(separate), actual=len(rows)+len(separate),
                tokens_including_research_only=sum(r['tokens'] for r in separate.values()) + sum(
                    r['resources']['tokens'] for r in rows.values()),
                reviewed=results(list(rows.values())), identities=len(tasks),
                measured_now=sum(bool(t['actual']) for t in tasks.values()),
                ever_recorded=sum(bool(t['actual'] or t['historical']['records']) for t in tasks.values()),
                repeated_submission_hashes={k:v for k,v in final.items() if v>1}, tasks=tasks)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('--waves',nargs='+',required=True)
    parser.add_argument('--blocks',nargs='+',required=True)
    args = parser.parse_args()
    data = build(Path('experiments/rollout-calibration-v1'),args.waves,args.blocks)
    with args.output.open('x') as f:
        json.dump(data,f,indent=2,ensure_ascii=False)
        f.write('\n')
    print(data['reviewed'])
