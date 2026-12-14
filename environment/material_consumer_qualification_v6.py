"""Actual zero-model SDK/grade qualification for a selected material domain.

This qualifies the consumer path, not a new task's functional correctness.
Concrete task admission remains the domain adapter's responsibility.
"""
import argparse
import json
from pathlib import Path
from environment.material_domains_v6 import load
from environment.native_tools.run_material_v6 import unchanged, required_sources, ROOT
from environment.native_tools.mechanism_audit_v1 import audit
from environment.ahb_router_backend_v1 import read,sha


def write_new(path, value):
    with Path(path).open('x') as f:json.dump(value,f,indent=2);f.write('\n')


def qualify(planfile,episode,out):
    planfile,episode=Path(planfile).resolve(),Path(episode).resolve()
    plan=read(planfile);r=read(episode/'result.json')
    if (not unchanged(plan) or plan['mode']!='mechanism' or len(plan['trials'])!=1
            or read(episode/'freeze.json')!=plan or r.get('schema')!='native-engineering-material-rollout-v6'
            or r.get('mode')!='mechanism' or r.get('error') is not None or r.get('run_error') is not None
            or r.get('solver_stop_confirmed') is not True or r.get('submitted') is not True
            or (r['actions'],r['edits'],r['public_test_calls'],r['model_requests_allowed'],r['model_responses'])!=(5,1,1,0,0)):
        raise ValueError('No complete actual SDK consumer qualification')
    row=plan['trials'][0];profile=load(plan['domain']);a=profile.validate(row['admission'],plan['config'])
    if (r['domain']!=plan['domain'] or r['plan_sha256']!=sha(planfile) or r['trial_id']!=row['trial_id']
            or r['task_id']!=a['task_id'] or r['admission_sha256']!=sha(row['admission'])
            or r['package_manifest_sha256']!=a['package_manifest_sha256']):
        raise ValueError('Consumer and admitted task identities differ')
    backend=profile.Backend(a['package'],a['package_manifest_sha256'],plan['config'],row['inputs'],row['seeds'])
    if (sha(plan['config'])!=plan['config_sha256'] or row['input_sha256']!=backend.input_sha256
            or row['admission_sha256']!=sha(row['admission']) or row['task_id']!=a['task_id']
            or (plan['max_actions'],plan['max_tests'],plan['max_requests'])!=(20,2,20)):
        raise ValueError('Unexpected plan or admission')
    events=read(episode/'events.json');calls=read(episode/'session/native-calls.json')
    requests=read(episode/'session/native-requests.json') if (episode/'session/native-requests.json').exists() else []
    checked=audit(events,calls,requests,row['mechanism_calls'],True)
    if checked!=read(episode/'audit.json') or [c['observation'].get('status') for c in calls]!=[None,None,'EDITED','PASS','SUBMITTED','REJECTED']:
        raise ValueError('Actual SDK outcomes differ')
    if len([x for x in events if x.get('kind')=='stopped' and x.get('runtime_closed') is True])!=1:
        raise ValueError('No actual solver shutdown')
    if read(episode/'startup-probe.json')['exit_code']!=0:raise ValueError('Startup probe failed')
    submitted=episode/'session/submission/bridge.sv';h=sha(submitted)
    if h!=calls[2]['observation']['source_sha256'] or h!=calls[3]['observation']['source_sha256']:
        raise ValueError('Tested/edited/submitted artifact differs')
    if submitted.read_text() != (backend.package/'controls/reference_direct.sv').read_text().replace(
            'clk,rst_n,hsel', 'clk,input wire rst_n,hsel', 1):
        raise ValueError('Expected equivalent ANSI regrouping of the direct reference')
    grades=[]
    for relative,role in (('session/public-04','public'),('session/terminal','terminal'),('reserved-evaluation','heldout')):
        dest=episode/relative;before=read(dest/'result.json')
        checked_grade=backend.replay(dest,role)
        recovered=dict(read(dest/'evidence/grade/result.json'),audit=checked_grade,
                       package_manifest_sha256=backend.manifest_sha256,
                       evidence_sha256=sha(dest/'evidence.tgz'),input_sha256=backend.input_sha256[role])
        if recovered!=before or recovered['reward']!=1 or recovered['source_sha256']!=h or recovered['evaluation_role']!=role:
            raise ValueError('Actual independent grade differs')
        if role=='terminal' and recovered!=r['terminal']:raise ValueError('Terminal result differs')
        if role=='heldout' and recovered!=r['reserved_evaluation']:raise ValueError('Heldout result differs')
        grades.append(dict(role=role,reward=1,result_sha256=sha(dest/'result.json'),source_sha256=h))
    if r['input_sha256']!=backend.input_sha256:raise ValueError('Input roles differ')
    sources=sorted(required_sources(plan['domain'])|{'environment/material_consumer_qualification_v6.py'})
    files={str(p):sha(p) for p in episode.rglob('*') if p.is_file() and '__pycache__' not in p.parts and 'build' not in p.parts}
    files[str(planfile)]=sha(planfile)
    receipt=dict(schema='material-consumer-qualification-v6',qualified=True,plan=str(planfile),episode=str(episode),domain=plan['domain'],
        config_sha256=sha(plan['config']),sources={n:sha(ROOT/n) for n in sources},evidence_files=files,
        actual_sdk_calls=6,actual_independent_grades=grades,model_inference_requests=0,
        scope='This unchanged consumer and domain adapter; task admission checked separately. No model capability measurement.',
        limitations=['Fixed UID and network namespace shared; no complete adversarial OS-isolation claim.'])
    write_new(out,receipt);return receipt


def validate(path,config,domain):
    r=read(path)
    if r.get('schema')!='material-consumer-qualification-v6' or r.get('qualified') is not True or r['domain']!=domain or r['config_sha256']!=sha(config):
        raise ValueError('No matching consumer qualification')
    expected=required_sources(domain)|{'environment/material_consumer_qualification_v6.py'}
    if set(r['sources'])!=expected or any(sha(ROOT/n)!=h for n,h in r['sources'].items()):
        raise ValueError('Consumer sources changed')
    if not r['evidence_files'] or any(not Path(p).is_file() or sha(p)!=h for p,h in r['evidence_files'].items()):
        raise ValueError('Consumer evidence changed')
    # The receipt alone is insufficient. Reconstruct it from its original evidence.
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        expected=qualify(r['plan'],r['episode'],Path(tmp)/'review.json')
    if r!=expected:raise ValueError('Qualification receipt differs from evidence')
    return r


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('plan');p.add_argument('episode');p.add_argument('out');a=p.parse_args()
    r=qualify(a.plan,a.episode,a.out);print(json.dumps(dict(qualified=r['qualified'],domain=r['domain'],model_inference_requests=0)))
