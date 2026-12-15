"""Retrospective selection rules. Only audited training observations and costs."""
from collections import defaultdict
import json
from pathlib import Path

from research.semantic_calibration_v1 import trials, summarize


def cost_summary(rows):
    data = summarize(rows)
    seconds = sum(r['seconds'] for r in rows)
    for name in ['trusted','one','verified_repair_chain']:
        n = data[name]
        data['seconds_per_'+name] = round(seconds/n,2) if n else None
        data['tokens_per_'+name] = round(data['tokens']/n) if n else None
    for name in ['compiles','compile_seconds','simulation_seconds','model_step_seconds']:
        data[name] = round(sum(r[name] for r in rows),3)
    return data


def decide(rows):
    """No thresholds inferred as stable success probabilities from small groups."""
    d = cost_summary(rows)
    if any(not r['trusted'] and r['submitted'] for r in rows):
        decision = 'check_unresolved_grades_before_sampling'
    elif d['pass_lost']:
        decision = 'study_delivery_loss'
    elif d['verified_repair_chain'] and d['zero']:
        decision = 'repeat_mixed_condition_before_feedback_change'
    elif d['verified_repair_chain']:
        decision = 'replicate_observed_recovery'
    elif d['one']==len(rows) and all(r['first_test']=='PASS' for r in rows):
        decision = 'limit_near_duplicates_retain_delivery_examples'
    elif d['zero']:
        decision = 'inspect_repeated_failure_before_more_volume'
    else:
        decision = 'insufficient_or_unverified'
    return dict(summary=d,decision=decision,starts=[x['trial'] for x in rows])


def select(waves):
    groups, uses = defaultdict(list), defaultdict(list)
    seen = defaultdict(list)
    all_rows = list(trials(waves))
    for r in all_rows:
        key = r['trial']
        groups[r['condition']].append(r)
        if r['final']:
            seen[r['final']].append(key)
        if r['trusted'] and r['reward']==1:
            uses['correct_delivery'].append(key)
            if r['verified_repair_chain']:
                uses['verified_change_after_failure'].append(key)
            if r['edits']==1 and r['first_edit_delivered'] and r['first_edit_tested'] and r['first_test']=='PASS':
                uses['single_edit_public_pass_delivered'].append(key)
        if r['calls'] != r['executed']:
            uses['interaction_review'].append(key)
        if r['trusted'] and r['reward']==0:
            uses['confirmed_failure'].append(key)
        if r['regression']:
            uses['verified_regression'].append(key)
        if r['known_failure']:
            uses['known_failed_submit'].append(key)
        if r['pass_lost']:
            uses['pass_without_delivery'].append(key)
        if not r['trusted']:
            uses['exclude_from_binary_reward_selection'].append(key)
    return dict(scope='Post-study prioritization only. Overlapping candidate uses. No reserved outcomes. '
                      'Model steps are instrumented wall time. Compile and simulation costs cover public '
                      'and terminal only. Episode wall time includes independent evaluation where executed.',
                all_starts=cost_summary(all_rows),by_condition={k:decide(v) for k,v in groups.items()},
                uses=dict(uses),repeated_files={k:v for k,v in seen.items() if len(v)>1})


if __name__ == '__main__':
    import sys
    result = select(sys.argv[2:])
    with Path(sys.argv[1]).open('x') as stream:
        json.dump(result,stream,indent=2)
        stream.write('\n')
