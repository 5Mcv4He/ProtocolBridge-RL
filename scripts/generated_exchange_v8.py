"""Export ordered-port AHB sessions after controller and independent grade replay.

Older study versions retain their original dispatch. A v5 transport is not
enough to select the new source policy. Require the exact qualified plan.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from environment import ahb_consumer_v3 as consumer, task_pool_v13 as pool
from environment.ahb_backend_v1 import ROOT, sha, read
from environment.native_tools.audit import audit
from environment.native_tools.controller_v3 import Controller
from environment.native_tools.package_batch import evidence_files
from environment.package_session import Session
from scripts import generated_exchange_v7, material_exchange_v6 as projection
from task_families.repair_conditions_v2 import require


def grade(directory, backend, role, source):
    value = read(directory/'result.json')
    candidate = directory/'candidate.sv'
    require(sha(candidate) == source == value['source_sha256'] and value['evaluation_role'] == role,
            'Wrong candidate or role')
    reason = consumer.source_policy(candidate.read_text())
    if reason:
        require(not (directory/'deployment.json').exists() and value == dict(
            category='invalid_submission', reward=None, reason=reason, verification_complete=False,
            source_sha256=source, evaluation_role=role), 'Unverified precheck')
        return value
    return pool.replay_grade(directory, backend, role)


def check(path):
    root = Path(path)
    plan, result = read(root/'freeze.json'), read(root/'result.json')
    row, = plan['trials']
    require(plan['runner'] == consumer.RUNNER and plan['mode']=='model', 'Not an ordered-port model plan')
    pool.authorize(plan)
    seal = read(root/'completion.json')
    require(seal['evidence_files']==evidence_files(root) and sha(root/'result.json')==seal['result_sha256']
            and sha(root/'freeze.json')==seal['plan_sha256']==result['plan_sha256'], 'Changed run')
    require(read(root/'started.json') == dict(plan_sha256=result['plan_sha256'],mode='model',
            trial_id=row['trial_id'],phase='before_bootstrap_delivery'), 'Unbound launch')
    require(result['solver_stop_confirmed'] and not result['error'] and result['frozen_sources_unchanged']
            and result['schema']=='native-engineering-material-rollout-v5'
            and all(result[k]==plan[k] for k in ('domain','mode','model'))
            and all(result[k]==row[k] for k in ('task_id','trial_id','input_sha256','admission_sha256')),
            'Unverified completion')
    a = consumer.validate_instance(plan['domain'], row['admission'], plan['config'])
    package = Path(a['package'])
    backend = consumer.backend(package, a['package_manifest_sha256'], plan['config'], row['inputs'], row['seeds'])
    require(result['package_manifest_sha256']==backend.manifest_sha256, 'Wrong package')
    session = root/'session'
    events = read(root/'events.json')
    calls, requests = [read(session/name) for name in ('native-calls.json','native-requests.json')]
    require(events[-1]['kind']=='stopped' and events[-1]['runtime_closed'] and result['model_responses']>0
            and result['model_responses']==sum(bool(r['response_received']) for r in requests)
            and result['reported_tokens']==sum((r.get('usage') or {}).get('totalTokens',0) for r in requests)
            and audit(events,calls,requests,result['submitted'])==read(root/'audit.json'), 'Receipt mismatch')
    tests = set()

    def replay(source, dest, phase):
        require(phase=='public' and dest.name not in tests, 'Unexpected replay')
        tests.add(dest.name)
        return grade(session/dest.name,backend,phase,sha(source))

    with TemporaryDirectory() as temp:
        work = Path(temp)/'work'
        work.mkdir()
        for name in ('spec.md','workspace/bridge.sv'):
            (work/Path(name).name).write_bytes((package/name).read_bytes())
        s = Session(backend.task,work,Path(temp)/'session',replay,plan['max_actions'],plan['max_tests'])
        ctrl = Controller(s,plan['max_requests'])
        for e in events:
            if e['kind'] in ('model_request','tool_request'):
                ctrl.dispatch(deepcopy(e))
                if e['kind']=='tool_request':
                    ctrl.returned(e['call_id'])
            elif e['kind']=='notification':
                ctrl.response_received(e['notification'].get('payload',{}).get('event',{}))
        require(ctrl.calls==calls and ctrl.requests==requests and s.trace==read(session/'trace.json')
                and read(s.out/'session.json')==read(session/'session.json')
                and tests=={f.name for f in session.glob('public-*')}
                and (s.actions,s.edits,s.tests,s.submitted)==tuple(result[k] for k in
                     ('actions','edits','public_test_calls','submitted')), 'Replay mismatch')
        for f in s.out.glob('candidate-*'):
            require(sha(f)==sha(session/f.name),'Edit mismatch')
        terminal, reserved = dict(reward=None,category='agent_incomplete'), None
        if s.submitted:
            final = sha(s.out/'submission/bridge.sv')
            require(final==sha(session/'submission/bridge.sv'),'Submission mismatch')
            terminal = grade(session/'terminal',backend,'terminal',final)
            reserved = grade(root/'reserved-evaluation',backend,'heldout',final)
        else:
            require(not (session/'terminal').exists() and not (root/'reserved-evaluation').exists(),
                    'Grade without submission')
        require(result['terminal']==terminal==read(root/'terminal.json')
                and result['reserved_evaluation']==reserved==read(root/'reserved-evaluation.json'),
                'Unbound grade')
    return dict(accepted=True, public_replays=len(tests), tool_calls_replayed=len(calls))


def resolve(runner):
    require(runner==consumer.RUNNER,'Wrong consumer')
    return consumer, None, consumer._runtime, 5


def export(plan, episode_or_runs, out):
    plan, path, out = map(Path,(plan,episode_or_runs,out))
    design = read(plan)
    if design.get('runner') != consumer.RUNNER:
        return generated_exchange_v7.export(plan,path,out)
    require(sha(plan)==sha(path/'freeze.json'), 'Plan mismatch')
    # Load in a separate namespace. Original v18 replay uses a different backend.
    adapter = consumer._profile(projection)
    adapter.resolve_profile = resolve
    adapter.replay = check
    result = adapter.export(plan,path,out)
    require(result['records']==1,'Run quarantined. No audited model record')
    file = out/'training/rollouts.jsonl'
    row = read(file)
    require(not row['quality_review']['active_holds'],'Active quality hold')
    row['schema']='pb-tool-trajectory-v19'
    row['versions'].update(runner=consumer.RUNNER,release_sha256=sha(pool.RELEASE),
                           qualification_sha256=design['selection']['consumer_qualification_sha256'])
    file.write_text(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n')
    manifest = out/'manifest.json'
    data = read(manifest)
    data['files']['training/rollouts.jsonl']=sha(file)
    data.update(schema='pb-exchange-manifest-v19',exporter_sha256=sha(__file__),
                auditor_sha256=sha(__file__),grade_auditor_sha256=sha(pool.__file__),
                offline_dependencies={n:sha(ROOT/n) for n in (
                    'scripts/generated_exchange_v8.py','scripts/material_exchange_v6.py',
                    'environment/task_pool_v13.py','environment/task_pool_v4.py',
                    'environment/ahb_consumer_v3.py','environment/ahb_semantic_v2.py',
                    'environment/native_tools/package_batch.py')})
    projection.write(manifest,data)
    return dict(result,manifest_sha256=sha(manifest))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ('plan','episode_or_runs','out'):
        parser.add_argument(key)
    print(json.dumps(export(**vars(parser.parse_args()))))
