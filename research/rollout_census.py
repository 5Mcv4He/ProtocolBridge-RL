"""Project verified native exchanges onto action order, bytes, receipt and cost.

Training projections never open evaluation records. A completed runtime and
an actually graded submission are independent requirements.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

from research.evaluation_inventory import digest, read
from research.trajectory_uses import analyze, load_training, sha


def project(row, manifest, plan, *, runtime=None):
    audit = row['audit']
    analysis = analyze(row, manifest)
    if not audit['accepted'] or analysis['binding_issues']:
        raise ValueError('Incomplete native audit or inconsistent binding')
    requests = row['model_requests']
    replies = sum(bool(x.get('response_received')) for x in requests)
    if not replies or replies != audit['model_responses']:
        raise ValueError('No verified model response or inconsistent request count')
    calls = row['native_calls']
    received = {c['action_index'] for c in calls if c['model_receipt_confirmed']}
    if len(received) != audit['observations_in_completed_model_requests']:
        raise ValueError('Receipt count differs')
    trial = next(t for t in plan['trials'] if t['task_id']==row.get('base_task_id',row['task_id']))
    outcome = row['outcome']
    reward, submitted = outcome['reward'], outcome['submitted']
    final = analysis['final_source_sha256']
    if bool(final) != submitted or audit['submitted'] != submitted:
        raise ValueError('Submission evidence differs')
    if (row.get('quality_review') or {}).get('active_holds'):
        raise ValueError('Profile needs quality review')
    history = []
    edits = []
    for event in row['tool_events']:
        i, a, obs = event['action_index'], event['action'], event['observation']
        action = a.get('tool')
        entry = dict(index=i, tool=action, executed=event['executed'], received=i in received,
                     status=obs.get('status'), category=obs.get('category'))
        if action=='edit' and event['executed'] and obs.get('status')=='EDITED':
            source = a['content_artifact']['sha256']
            if obs.get('source_sha256',source)!=source:
                raise ValueError('Edit projection differs')
            edits.append((i,source))
            entry['sha256'] = source
        if action=='read':
            entry['file'] = obs.get('file')
        if action=='submit' and event['executed']:
            entry['sha256'] = final
        history.append(entry)
    tests = analysis['public_tests']
    for t in tests:
        if not t['sha256']:
            raise ValueError('Unbound test')
        t['received'] = t['action'] in received
        next(h for h in history if h['index']==t['action'])['sha256'] = t['sha256']
    if (len(tests)>plan['max_tests'] or len(history)>plan['max_actions'] or replies>plan['max_requests']
            or len(calls)!=audit['generated_calls'] or len(history)!=row['resources']['actions']):
        raise ValueError('Native counts outside frozen limits')
    if len(tests)!=row['resources']['public_test_calls']:
        raise ValueError('Missing public verdict')
    final_tests = [t for t in tests if t['sha256']==final]
    states = sorted({t['status'] for t in final_tests})
    if 'PASS' in states and 'FAIL' in states:
        raise ValueError('Conflicting same-source public results require review')
    verified = final and 'PASS' in states
    failure = [t for t in tests if t['received'] and t['status']=='FAIL']
    # A change after a returned failure is evidence of chronology only. Manual
    # defect review is required before promoting any sequence to a repair.
    changed = [t for t in failure if final and t['sha256']!=final
               and any(i>t['action'] and s==final for i,s in edits)]
    term = row.get('terminal_summary')
    if term is None and runtime is not None and row['schema']=='pb-tool-trajectory-v9':
        # v9 omits terminal hashes from the training projection. Reconstruct
        # the link from the original grade and immutable submission only.
        from scripts.check_native_replay_v4 import check
        if not check(runtime)['accepted'] or sha(runtime/'freeze.json') != row['versions']['plan_sha256']:
            raise ValueError('Unverified v9 runtime')
        term = read(runtime/'terminal.json')
    reviewed = bool(term and not outcome.get('infrastructure') and submitted and reward in (0,1))
    uses = []
    if reviewed and reward==1:
        if term.get('verification_complete') is not True or outcome.get('valid_submission') is not True:
            raise ValueError('Incomplete success')
        uses.append('correct_delivery_candidate')
        if changed:
            retested = any(a['action']<b['action'] and b['received'] and b['status']=='PASS'
                           for a in changed for b in final_tests)
            uses.append('review_public_fix' if retested else 'review_terminal_fix')
    if reviewed and reward==0:
        uses.append('terminal_failure')
        if failure:
            uses.append('failure_after_feedback')
    if analysis['regression_evidence']:
        uses.append('public_pass_to_fail')
    if 'FAIL' in states:
        uses.append('known_fail_at_submit' if any(t['received'] and t['status']=='FAIL' for t in final_tests)
                    else 'failed_source_no_receipt')
    if submitted and not final_tests:
        uses.append('untested_submission')
    if analysis['rejections'] or not submitted:
        uses.append('interaction_review')
    if not reviewed:
        uses.append('exclude_from_reward_selection')
    if final and edits and edits[-1][1] != final:
        raise ValueError('Final artifact differs from last edit')
    if reviewed and (term.get('source_sha256')!=final or term.get('reward')!=reward):
        raise ValueError('No matching terminal evidence')
    first = edits[0][1] if edits else None
    inputs = row.get('task_inputs') or {}
    common = {k:plan.get(k) for k in ('model','reasoning_effort','max_actions','max_requests','max_tests','max_output_tokens','harness')}
    common.update(profile=plan['schema'], source_digest=digest(plan['source_files']),
                  task=row['task_id'], input_digest=digest(trial.get('input_sha256',plan.get('phase_input_sha256'))),
                  materials=digest(inputs), prompt=digest(row['initial_prompt']))
    return dict(task_id=row['task_id'],base_task_id=trial['task_id'],trial_id=trial['trial_id'],
                episode_id=row['episode_id'],manifest_sha256=manifest,condition_sha256=digest(common),
                condition=common, schema=row['schema'], model_responses=replies,requests_allowed=audit.get('requests_allowed',sum(x['allowed'] for x in requests)),
                calls=len(calls),executed=audit['executed_operations'],received=len(received),
                actions=history,tests=tests,changed_edits=analysis['changed_edits'],
                first_edited_source_tested=any(t['sha256']==first and t['action']>edits[0][0] for t in tests) if edits else None,
                first_test=tests[0]['status'] if tests else None,final_public=states if submitted else None,
                remaining_tests=plan['max_tests']-len(tests),final_sha256=final,
                outcome=outcome,grade_bound=reviewed,uses=uses,resources=row['resources'])


def summarize(rows):
    if len({x['episode_id'] for x in rows})!=len(rows):
        raise ValueError('Duplicate episode')
    return dict(audited=len(rows), submitted=sum(r['outcome']['submitted'] for r in rows),
                trustworthy=sum(r['grade_bound'] for r in rows),
                ones=sum(r['outcome']['reward']==1 for r in rows),
                zeros=sum(r['outcome']['reward']==0 for r in rows),
                nulls=sum(r['outcome']['reward'] is None for r in rows),
                unique_submissions=len({r['final_sha256'] for r in rows if r['final_sha256']}),
                uses=dict(Counter(k for r in rows for k in r['uses'])),
                tokens=sum(r['resources']['tokens'] for r in rows))


def block(directory):
    directory = Path(directory)
    results = read(directory/'runs/results.json')
    composed = 'trials' in results and 'completed_records' not in results
    expected = results['completed'] if composed else results['completed_records']
    if composed and (len(results['trials']) != expected or
                     sha(directory/'study-plan.json') != sha(directory/'runs/study-plan.json')):
        raise ValueError('Unmatched package study')
    rows = []
    for path in sorted(directory.glob('exchange/*/manifest.json')):
        plan = directory/('study-plan.json' if composed else path.parent.name+'.json')
        receipt = read(directory/(path.parent.name+'-export.json'))
        h = receipt['manifest_sha256']
        if sha(path)!=h:
            raise ValueError('Unexpected exchange manifest')
        source, = load_training(path,h)
        if source['versions']['plan_sha256']!=sha(plan):
            raise ValueError('Plan mismatch')
        row = project(source,h,read(plan),runtime=directory/'runs'/path.parent.name)
        if row['outcome']['reward'] in (0,1) and not row['grade_bound']:
            raise ValueError('Missing grade binding')
        row.update(export_seconds=receipt['wall_seconds'])
        rows.append(row)
    if not rows or len(rows)!=expected:
        raise ValueError('Reconcile missing exports before aggregating')
    return rows


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('blocks',nargs='+',type=Path)
    args = parser.parse_args()
    rows = [r for b in args.blocks for r in block(b)]
    report = dict(schema='native-census-analysis-v1',summary=summarize(rows),rows=rows)
    with args.out.open('x') as f:
        json.dump(report,f,indent=2)
        f.write('\n')
    print(report['summary'])
