"""Summarize actual measurements after selection. Ignore reserved verdicts."""
from collections import defaultdict
import argparse
import json
from pathlib import Path

from research.evaluation_inventory import read


def rollup(costs):
    counts = defaultdict(list)
    for g in costs:
        for stage in ('compile','simulation'):
            calls = g.get(stage+'_attempts',g.get(stage+'s'))
            if calls is None:
                raise ValueError('Unknown EDA invocation count')
            counts[stage+'_calls'].append(calls)
            elapsed = g.get(stage+'_wall_seconds',g.get(stage+'_seconds'))
            if elapsed is not None:
                counts[stage+'_wall_s'].append(elapsed)
                counts[stage+'_timed_calls'].append(calls)
            cpu = g.get(stage+'_cpu_seconds_reported')
            if cpu is not None:
                counts[stage+'_cpu_s'].append(cpu)
        for name in ('synthesis','independent_reference','own_netlist','formal','equivalence_flow'):
            if g.get(name+'_seconds') is not None:
                counts[name+'_s'].append(g[name+'_seconds'])
                counts[name+'_calls'].append(1)
    return {k:round(sum(v),4) for k,v in counts.items()}


def estimate(root, waves):
    measured = {}
    stages = defaultdict(list)
    for wave in waves:
        folder = root/wave
        held = {x['trial_id']:x.get('cost') for x in read(folder/'independent.json')['rows']}
        for x in read(folder/'summary.json')['rows']:
            k = x['trial_id']
            if k in measured:
                raise ValueError('Duplicate timing record')
            r = x['resources']
            work = x.get('observed_grade_costs',r.get('grade_costs_training'))
            if work is None:
                raise ValueError('Missing cost projection')
            for grade in work:
                stages[grade['role']].append(grade)
            reserve = held.pop(k)
            if reserve:
                stages['heldout'].append(reserve)
            measured[k] = dict(task_id=x['task_id'],tokens=r['tokens'],actions=r['actions'],
                               model_step_s=r['model_step_wall_seconds'],replies=x['model_responses'],
                               execution_s=x['execution_seconds'], export_s=x['export_seconds'],
                               solve_and_terminal=rollup(work),heldout=rollup([reserve] if reserve else []))
        for special in read(folder/'inventory.json').get('research_only',[]):
            r = read(special['file'])
            k = r['trial_id']
            if k in measured:
                raise ValueError('Duplicate research-only row')
            work = [e['cost'] for e in r['public']]
            stages['public'].extend(work)
            stages['terminal'].append(r['terminal_cost'])
            reserve = held.pop(k)
            stages['heldout'].append(reserve)
            measured[k] = dict(task_id=r['task_id'],tokens=r['tokens'],actions=r['actions'],
                               model_step_s=r['model_step_s'],replies=r['replies'],
                               execution_s=r['wall_s'],export_s=None,
                               solve_and_terminal=rollup(work+[r['terminal_cost']]),heldout=rollup([reserve]))
        if held:
            raise ValueError('Unmatched evaluation cost')
    return dict(schema='rollout-costs-v1',waves=waves,scope=(
        'Measured stages only. Nested intervals overlap. Per-run wall is not window wall. '
        'Composed VCS reports CPU only. Missing costs are unavailable. API currency unknown.'),
        episodes=measured, totals={key:round(sum(r[key] for r in measured.values()),4)
                                  for key in ('tokens','actions','model_step_s','replies','execution_s')},
        phases={k:rollup(v) for k,v in stages.items()},eda=rollup(sum(stages.values(),[])))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('waves',nargs='+')
    args = parser.parse_args()
    ledger = estimate(Path('experiments/rollout-calibration-v1'),args.waves)
    with args.out.open('x') as f:
        json.dump(ledger,f,indent=2)
        f.write('\n')
    print(ledger['totals'],ledger['eda'])
