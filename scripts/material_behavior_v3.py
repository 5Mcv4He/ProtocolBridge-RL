"""Analyze audited actual actions; never rank by heldout or test unseen candidates."""
import argparse,json
from pathlib import Path
from environment.ahb_backend_v1 import read,sha
def check(episode):
    schema=read(Path(episode)/'freeze.json')['schema']
    modules={'native-engineering-material-study-v1':'scripts.check_material_replay',
             'native-engineering-material-study-v2':'scripts.check_material_replay_v2',
             'native-engineering-material-study-v3':'scripts.check_material_replay_v3'}
    if schema not in modules:raise ValueError('Unsupported material profile')
    from importlib import import_module
    return import_module(modules[schema]).check(episode)
def grade_cost(path,domain):
    if domain=='apb_register_v2':
        from scripts.material_grade_audit_v2 import grade_cost as measure
    else:
        from scripts.material_grade_audit import grade_cost as measure
    return measure(path,domain)


def analyze(episode):
    p=Path(episode);verified=check(p);r=read(p/'result.json');trace=read(p/'session/trace.json');calls=read(p/'session/native-calls.json')
    receipts={x['action_index']:x for x in calls if x['action_index'] is not None};edits=[];tests=[]
    for event in trace:
        if not event['executed']:continue
        n=event['action_index'];tool=event['action']['tool'];o=event['observation']
        if tool=='edit':edits.append(dict(action_index=n,source_sha256=o['source_sha256']))
        if tool=='test' and o['status'] in ('PASS','FAIL','ENV_ERROR','INVALID'):
            d=p/'session'/('public-%02d'%n);g=read(d/'result.json')
            tests.append(dict(action_index=n,source_sha256=g['source_sha256'],verdict=o['status'],category=o.get('category'),
                model_receipt_confirmed=receipts[n]['model_receipt_confirmed'],feedback=o,cost=grade_cost(d,r['domain'])))
    final=r['terminal'].get('source_sha256');same=[t for t in tests if t['source_sha256']==final]
    pairs=[dict(before=a['source_sha256'],after=b['source_sha256'],after_action=b['action_index']) for a,b in zip(tests,tests[1:])
        if a['verdict']=='PASS' and b['verdict']=='FAIL' and b['category'] in ('protocol_timing_error','transaction_functional_error') and a['source_sha256']!=b['source_sha256']]
    return dict(schema='audited-material-behavior-v3',task_id=r['task_id'],trial_id=r['trial_id'],domain=r['domain'],audit=verified,
        edits=edits,public_tests=tests,final_source_sha256=final,final_public_verdict=same[-1]['verdict'] if same else ('UNTESTED' if final else 'UNSUBMITTED'),
        final_known_public_failure=bool(same and same[-1]['verdict']=='FAIL'),
        edits_after_last_public_test=sum(e['action_index']>tests[-1]['action_index'] for e in edits) if tests else len(edits),
        observed_public_pass_to_fail=pairs,executed_action_count=r['actions'],proposed_tool_calls=len(calls),
        rejected_calls=sum(not x['executed'] for x in calls),
        terminal_reward=r['terminal']['reward'],terminal_category=r['terminal']['category'],tokens=r['reported_tokens'],wall_seconds=r['wall_seconds'],
        scope='Training-side outcomes and actual delivered public feedback only; no heldout selection or posthoc candidate grading.')


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('episode');a.add_argument('out');x=a.parse_args();r=analyze(x.episode)
    with Path(x.out).open('x') as f:json.dump(r,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps(dict(trial=r['trial_id'],final_public_verdict=r['final_public_verdict'],terminal_reward=r['terminal_reward'])))
