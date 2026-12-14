"""Close a native sampling window with a pool join, byte-level behavior and separate costs."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from research.calibration_costs import estimate
from research.calibration_map import build, plans, reviewed
from research.evaluation_inventory import read
from research.trajectory_uses import analyze, load_training, sha

ROOT = Path('experiments/rollout-calibration-v1')


def behavior(row, source):
    """Never promote a changed edit alone to an engineering repair."""
    facts = analyze(source, row['manifest_sha256'])
    tests = row['tests']
    if [dict(t, received=any(c['action_index'] == t['action'] and c['model_receipt_confirmed']
                             for c in source['native_calls'])) for t in facts['public_tests']] != tests:
        raise ValueError('Different observed tests')
    edits = [e for e in row['actions'] if e['status'] == 'EDITED' and e['executed']]
    if [(e['index'], e['sha256']) for e in edits] != [
            (e['action_index'], e['action']['content_artifact']['sha256'])
            for e in source['tool_events'] if e['executed'] and e['observation'].get('status') == 'EDITED']:
        raise ValueError('Different edited bytes')
    final = row['final_sha256']
    if row['grade_bound'] != (final is not None and row['outcome']['reward'] in (0, 1)
                              and not row['outcome']['infrastructure']):
        raise ValueError('Unresolved grade')
    outcome = row['outcome']
    # Exposure is directional. A message containing both test and edit cannot
    # have seen that test when it generated the edit.
    request = {x['response_event_seq']: x for x in source['model_requests'] if x['response_received']}
    prior = {c['id']: set(request[m['event_seq']]['prior_tool_results'])
             for m in source['model_messages'] for c in m['content'] if c['type']=='tool-call'}
    call = {x['action_index']: x['call_id'] for x in source['native_calls']}
    if len(prior) != len(source['native_calls']) or set(call.values()) != set(prior):
        raise ValueError('Unmatched native call')
    changed_after = []
    chronology = []
    for t in tests:
        if t['status'] != 'FAIL' or not t['received']:
            continue
        chronology.append(t['action'])
        later = [e for e in edits if e['index'] > t['action'] and e['sha256'] != t['sha256']
                 and call[t['action']] in prior[call[e['index']]]]
        if later:
            changed_after.append(dict(failed=t['action'], changed=later[0]['index'],
                                      rechecked=any(b['action'] > later[0]['index']
                                                    and b['sha256']==later[0]['sha256'] for b in tests)))
    submit = next((e['index'] for e in row['actions'] if e['status']=='SUBMITTED'), None)
    first = edits[0]['sha256'] if edits else None
    final_tests = [t for t in tests if final and t['sha256'] == final]
    last = [x['type'] for x in source['model_messages'][-1]['content']]
    return dict(last_reply_types=last, trial=row['trial_id'], task=row['task_id'], condition=row['condition_sha256'],
                reward=outcome['reward'], category=outcome['category'], submitted=bool(final),
                submitted_sha256=final, edited=len(edits), changes=facts['changed_edits'],
                first_edit_tested=any(t['sha256']==first and t['action']>edits[0]['index']
                                      for t in tests) if edits else None,
                first_edit_is_passing_submission=bool(first and first==final and outcome['reward']==1),
                first_test=tests[0]['status'] if tests else None,
                final_public=final_tests[-1]['status'] if final_tests else ('untested' if final else None),
                feedback_before_submit=any(call[t['action']] in prior[call[submit]]
                                           for t in final_tests) if submit else None,
                first_verdict_on_first_edit=next((t['status'] for t in tests
                    if first and t['sha256']==first and t['action']>edits[0]['index']), None),
                last_test=tests[-1]['status'] if tests else None,
                changed_after=changed_after, tests=len(tests), tests_left=row['remaining_tests'],
                received_failure_at=chronology, received_tests=sum(t['received'] for t in tests),
                rejections=len(facts['rejections']), calls=row['calls'], executed=row['executed'],
                received=row['received'], tags=row['uses'])


def join_pool(baseline, pool, report, costs):
    eligible = {x['task_id']: x for x in pool['tasks']}
    suspended = {x['task_id']: x for x in pool['withheld']}
    expected = {x['task_id'] for x in baseline['tasks'] if x['group'] in ('original_pool','pool_increment')}
    if (eligible.keys() & suspended.keys() or eligible.keys() | suspended.keys() != expected
            or len(eligible) != pool['count'] or len(expected) != pool['source_matched_count']):
        raise ValueError('Missing or conflicting pool members')
    for item in baseline['tasks']:
        key = item['task_id']
        entry = report['tasks'][key]
        history, counts = item['historical'], entry['reviewed']
        if key in expected:
            profile = (eligible.get(key) or suspended[key])
            if profile['admission_sha256'] != item['admission_sha256']:
                raise ValueError('Different admission')
            state = 'pool_open' if key in eligible else 'quality_hold'
        elif entry['actual']:
            state = 'native_exercised'
        else:
            state = 'source_only' if entry['finite_source_check'] else 'needs_recovery'
        rows = [costs['episodes'][k] for k in entry['planned'] if k in costs['episodes']]
        if len(rows) != entry['actual']:
            raise ValueError('Missing trial costs')
        # A missing trial is not a zero reward. Costs below describe this window only.
        yield dict(task_id=key, group=item['group'], family=item['family'], base_form=item['form'],
                   capabilities='|'.join(item['capabilities']), status=state,
                   initial_sha256=item['initial_sha256'], spec_sha256=item['spec_sha256'],
                   historical_records=history['records'], historical_full=history['tool_trajectories'],
                   historical_one=history['one'], historical_zero=history['zero'], historical_null=history['null'],
                   planned=len(entry['planned']), new=entry['actual'], audited=counts['audited'],
                   valid_audited=counts['valid'], trustworthy=counts['trustworthy'], one=counts['ones'],
                   zero=counts['zeros'], null=entry['raw_nulls'], no_submit=counts['no_submission'],
                   research_only=len(entry['research_only']), tokens=sum(x['tokens'] for x in rows),
                   execution_s=round(sum(x['execution_s'] for x in rows),3),
                   conditions='|'.join(c['task_id']+'@'+c['condition_sha256'] for c in entry['conditions']),
                   slots='|'.join(entry['planned']))


def release(root, waves, blocks):
    report = build(root, waves, blocks)
    rows = reviewed(root, waves, plans(root, blocks))
    features = []
    for wave in waves:
        index = read(root/wave/'inventory.json')
        for ref in index['exports']:
            path = Path(ref['manifest'])
            source, = load_training(path, ref['sha256'])
            features.append(behavior(rows[path.parent.name], source))
    # Independent verdicts are never used above. Only cost projections enter the join.
    costs = estimate(root, waves)
    if costs['totals']['tokens'] != report['tokens_including_research_only']:
        raise ValueError('Different token accounting')
    pool = root/'pool-v10.json'
    table = list(join_pool(read(root/'baseline.json'), read(pool), report, costs))
    report.update(pool_sha256=sha(pool), states=dict(Counter(x['status'] for x in table)))
    report['audit_counts'] = dict(
        proposed=sum(x['calls'] for x in features),
        executed=sum(x['executed'] for x in features),
        result_received=sum(x['received'] for x in features),
        tests_received=sum(x['received_tests'] for x in features),
        first_edits_tested=sum(bool(x['first_edit_tested']) for x in features),
        pass_no_submission_text_only=sum(x['last_test']=='PASS' and not x['submitted']
                                         and x['last_reply_types']==['text'] for x in features),
        unique_passing_submissions=len({x['submitted_sha256'] for x in features if x['reward']==1}),
        final_public_counts=dict(Counter(x['final_public'] or 'no_submission' for x in features)),
        delivery_after_failure=sum(bool(x['received_failure_at']) and x['reward']==1 for x in features))
    return report, costs, table, features


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('out', type=Path)
    parser.add_argument('--waves', nargs='+', required=True)
    parser.add_argument('--blocks', nargs='+', required=True)
    args = parser.parse_args()
    report, costs, table, features = release(ROOT, args.waves, args.blocks)
    args.out.mkdir()
    for name, data in [('map',report),('costs',costs),('behavior',features)]:
        with (args.out/(name+'.json')).open('x') as output:
            json.dump(data, output, indent=2, ensure_ascii=False)
            output.write('\n')
    with (args.out/'tasks.csv').open('x', newline='') as output:
        writer = csv.DictWriter(output, list(table[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(table)
    print(report['states'], report['reviewed'])


if __name__ == '__main__':
    main()
