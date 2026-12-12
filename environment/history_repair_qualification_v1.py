"""Independent replay of actual repair-view SDK and four EDA grades.

Scripted legal source delivery is mechanism acceptance, never a model repair.
The source-matched native permission/budget receipt is reused explicitly.
"""
import argparse
import json
import copy
import tempfile
from environment.package_session import Session
from environment.native_tools.controller_v3 import Controller
from pathlib import Path
from environment.native_tools import run_history_repair_v1 as native
from environment.native_tools.mechanism_audit_v1 import audit
from environment.material_domains_v1 import load
from environment.material_consumer_qualification_v1 import validate as base_qualification
from scripts.material_grade_audit import audit_grade
from environment.history_repair_view_v1 import resolve
from environment.frozen_eda_job_v1 import sha


def read(p):
    return json.loads(Path(p).read_text())


def qualify(planfile, episode, out):
    planfile, episode = Path(planfile).resolve(), Path(episode).resolve()
    plan, result = read(planfile), read(episode/'result.json')
    if (plan.get('schema') != 'native-history-repair-study-v1'
            or not native.unchanged(plan) or plan['mode'] != 'mechanism'
            or len(plan['trials']) != 1 or read(episode/'freeze.json') != plan
            or result.get('schema') != native.VERSION or result.get('mode') != 'mechanism'
            or result.get('error') is not None or result.get('run_error') is not None
            or result.get('solver_stop_confirmed') is not True or result.get('submitted') is not True
            or (result['actions'],result['edits'],result['public_test_calls'],
                result['model_requests_allowed'],result['model_responses']) != (7,1,2,0,0)):
        raise ValueError('No complete actual zero-model repair execution')
    row = plan['trials'][0]
    base_qualification(plan['consumer_qualification'],plan['config'],plan['domain'])
    if sha(plan['consumer_qualification']) != plan['consumer_qualification_sha256']:
        raise ValueError('Base consumer qualification changed')
    a = load(plan['domain']).validate(row['admission'],plan['config'])
    starter, meta = resolve(row['repair'],plan['domain'],row['admission'],plan['config'],row['task_id'])
    if (result['plan_sha256'] != sha(planfile) or result['trial_id'] != row['trial_id']
            or result['task_id'] != meta['repair_id'] or result['base_task_id'] != a['task_id']
            or result['repair_binding'] != row['repair']
            or result['admission_sha256'] != sha(row['admission'])
            or result['package_manifest_sha256'] != a['package_manifest_sha256']):
        raise ValueError('Repair/base identity mismatch')
    backend = load(plan['domain']).Backend(a['package'],a['package_manifest_sha256'],plan['config'],row['inputs'],row['seeds'])
    if result['input_sha256'] != backend.input_sha256 or row['input_sha256'] != backend.input_sha256:
        raise ValueError('Wrong role inputs')
    events,calls = read(episode/'events.json'),read(episode/'session/native-calls.json')
    request_file = episode/'session/native-requests.json'
    requests = read(request_file) if request_file.exists() else []
    checked = audit(events,calls,requests,row['mechanism_calls'],True)
    if checked != read(episode/'audit.json'):
        raise ValueError('SDK feedback audit differs')
    if ([c['request']['name'] for c in calls] != ['read','read','test','edit','test','test','submit','edit']
            or [c['observation'].get('status') for c in calls] != [None,None,'FAIL','EDITED','PASS','REJECTED','SUBMITTED','REJECTED']
            or calls[5]['observation'].get('reason') != 'test_budget_exhausted'
            or calls[7]['executed'] or not all(c['transport_returned'] for c in calls)):
        raise ValueError('Repair execution/budget/finalization differs')
    if (calls[0]['observation'] != dict(file='spec.md',content=(starter/'spec.md').read_text())
            or calls[1]['observation'] != dict(file='bridge.sv',content=(starter/'workspace/bridge.sv').read_text())
            or sha(episode/'work/spec.md') != sha(starter/'spec.md')
            or set(p.name for p in (episode/'work').iterdir()) != {'spec.md','bridge.sv'}):
        raise ValueError('Solver materials differ from canonical two-file repair view')
    session = read(episode/'session/session.json')
    if session['initial_sha256'] != meta['initial_sha256'] or session['task_id'] != meta['repair_id']:
        raise ValueError('Wrong starting candidate')
    final_hash = sha(episode/'session/submission/bridge.sv')
    if (calls[2]['observation']['source_sha256'] != meta['initial_sha256']
            or any(calls[i]['observation']['source_sha256'] != final_hash for i in (3,4,6))
            or sha(episode/'work/bridge.sv') != final_hash):
        raise ValueError('Candidate/test/submission binding differs')
    for i in (2,4):
        if set(calls[i]['observation']) != {'status','category','source_sha256','remaining_test_calls'}:
            raise ValueError('Unapproved grading feedback fields')
    if {p.name for p in (episode/'session').glob('public-*')} != {'public-03','public-05'}:
        raise ValueError('Unexpected public execution')
    grades = []
    for directory,role,reward,h in (
            ('session/public-03','public',0,meta['initial_sha256']),
            ('session/public-05','public',1,final_hash),
            ('session/terminal','terminal',1,final_hash),
            ('reserved-evaluation','heldout',1,final_hash)):
        dest=episode/directory; r=read(dest/'result.json')
        audit_grade(dest,a['package'],row,role,plan['domain'],plan['config'])
        if r['reward'] != reward or r['source_sha256'] != h or r['evaluation_role'] != role:
            raise ValueError('Wrong actual grade')
        if reward == 0 and r['category'] not in {'transaction_functional_error','protocol_timing_error'}:
            raise ValueError('Initial functional witness absent')
        if role == 'terminal' and r != result['terminal']:raise ValueError('Terminal mismatch')
        if role == 'heldout' and r != result['reserved_evaluation']:raise ValueError('Heldout mismatch')
        grades.append(dict(role=role,reward=reward,category=r['category'],source_sha256=h,result_sha256=sha(dest/'result.json')))
    if (len([x for x in events if x.get('kind')=='stopped' and x.get('runtime_closed') is True]) != 1
            or read(episode/'startup-probe.json')['exit_code'] != 0):
        raise ValueError('No confirmed actual solver shutdown')
    # Independently reconstruct structured observations, counters, and candidate
    # history. SDK response hashes alone cannot validate host-side projections.
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)/'work';work.mkdir()
        for name,src in [('spec.md',starter/'spec.md'),('bridge.sv',starter/'workspace/bridge.sv')]:
            (work/name).write_bytes(src.read_bytes())
        def replay_grade(candidate,dest,role):
            if role!='public' or dest.name not in ('public-03','public-05'):
                raise ValueError('Unexpected replay grade')
            saved=read(episode/'session'/dest.name/'result.json')
            if saved['source_sha256']!=sha(candidate):raise ValueError('Replay candidate differs')
            return saved
        task=dict(backend.task,task_id=meta['repair_id'])
        replay_session=Session(task,work,Path(tmp)/'session',replay_grade,plan['max_actions'],plan['max_tests'])
        controller=Controller(replay_session,plan['max_requests'])
        for event in events:
            if event.get('kind')=='tool_request':
                controller.dispatch(copy.deepcopy(event));controller.returned(event['call_id'])
        if controller.calls!=calls or controller.requests!=requests or replay_session.trace!=read(episode/'session/trace.json'):
            raise ValueError('Structured observation or repair Session replay differs')
        if read(replay_session.out/'session.json')!=session or sha(replay_session.out/'submission/bridge.sv')!=final_hash:
            raise ValueError('Replayed repair session identity differs')
    files={str(p):sha(p) for p in episode.rglob('*') if p.is_file() and 'build' not in p.parts and '__pycache__' not in p.parts}
    files[str(planfile)]=sha(planfile)
    receipt=dict(schema='history-repair-consumer-qualification-v1',qualified=True,domain=plan['domain'],
        config_sha256=sha(plan['config']),sources={n:sha(native.ROOT/n) for n in sorted(native.required_sources(plan['domain']))},
        evidence_files=files,base_consumer_qualification=plan['consumer_qualification'],
        base_consumer_qualification_sha256=sha(plan['consumer_qualification']),
        actual_sdk_calls=8,actual_independent_grades=grades,model_inference_requests=0,
        observations_exposed_to_model=0,new_functional_contracts=0,
        scope='Canonical witnessed historical AHB repair materials and this exact runner; each starter needs its own base admission and source witness.',
        limitations=['Deterministic reference edit is not a model repair.',
                    'Fixed UID and network namespace shared; no complete adversarial OS-isolation claim.'])
    with Path(out).open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
    return receipt


def validate(path,config,domain):
    r=read(path)
    if (r.get('schema') != 'history-repair-consumer-qualification-v1'
            or r.get('qualified') is not True or r['domain'] != domain or r['config_sha256'] != sha(config)
            or r['sources'] != {n:sha(native.ROOT/n) for n in sorted(native.required_sources(domain))}
            or not r['evidence_files'] or any(not Path(p).is_file() or sha(p)!=h for p,h in r['evidence_files'].items())
            or sha(r['base_consumer_qualification']) != r['base_consumer_qualification_sha256']):
        raise ValueError('Repair qualification changed or incomplete')
    base_qualification(r['base_consumer_qualification'],config,domain)
    return r


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    for n in ('planfile','episode','out'):p.add_argument(n)
    r=qualify(**vars(p.parse_args()))
    print(json.dumps(dict(qualified=r['qualified'],actual_sdk_calls=r['actual_sdk_calls'],model_inference_requests=0)))
