"""Reviewed tool projection with binding to each request, plus a separate reserved product."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import json

from environment.native_tools.package_batch import evidence_files
from .episode import read, sha, start
from .transport import digest, metering, require, solve, MODELS, LIMITS


def receipt(value):
    keys = ('source_sha256','category','reward','verification_complete','evaluation_role',
            'checked','compile_exit','simulation_exit','compile_seconds','simulation_seconds',
            'evidence_sha256','actual_hits','missed','false_alarms','vcs','resource_measurement','compile_wall_seconds','simulation_wall_seconds')
    return {k:value[k] for k in keys if k in value}


def export(folder, trial, task, provider, audit):
    """Call only after the family replay checked raw industrial evidence."""
    seal = read(folder/'completion.json')
    require(seal['result_sha256']==sha(folder/'result.json') and seal['evidence_files']==evidence_files(folder)
            and audit==read(folder/'result.json'),'Unsealed rollout')
    return project(folder,trial,task,provider,audit,sha(folder/'completion.json'))


def project(folder,trial,task,provider,audit,seal=None,starter=None):
    session = folder/'session'
    initial = {}
    for k in ('spec.md',task['deliverable']):
        path = folder/'work'/k
        if k!=task['deliverable']:
            initial[k]=path.read_bytes().decode()
    trace = read(session/'trace.json')
    for event in trace:
        obs = event['observation']
        if event['executed'] and event['action']['tool']=='read' and obs['file'] not in initial:
            initial[obs['file']]=obs['content']
    if starter is not None:
        require(sha(starter)==read(session/'session.json')['initial_sha256'],'Initial identity changed')
        initial[task['deliverable']]=starter.read_bytes().decode()
    calls = []
    for f in sorted(folder.glob('api-*.json')):
        v = read(f)
        r = v['response']
        require(not any(c['message'].get('reasoning_content') for c in r['choices']),'Review reasoning separately')
        response = {k:r[k] for k in ('model','system_fingerprint','created','choices','usage') if k in r}
        response['id'] = digest(r['id'])
        calls.append(dict(request=digest(v['request']),started=v['started'],seconds=v['ended']-v['started'],
                          response=response))
    checks = {p.name:receipt(read(p/'result.json')) for p in sorted(session.glob('public-*'))}
    row = dict(schema='cross-model-tools-v1',trial=trial,task=task,provider=provider,requested=MODELS[provider],
               exact_weights=None,behavior_probabilities=None,token_ids=None,invoice=None,
               limits=dict(LIMITS,tests=task.get('public_tests',4)),feedback='category',plan=sha(folder/'plan.json'),seal=seal,
               initial=initial,requests=calls,trace=trace,public=checks,terminal=receipt(read(folder/'terminal.json')),
               audit=audit,seconds=read(folder/'elapsed.json')['seconds'])
    if audit['submitted']:
        row['submission']=(session/'submission'/task['deliverable']).read_bytes().decode()
    replay(row)
    return row


def replay(row):
    """No model or hardware calls. Receipts are inputs, not a fresh industrial verdict."""
    requests = row['requests']
    used = []
    def send(i,body,timeout):
        e = requests[i-1]
        require(digest(body)==e['request'],'Request or feedback mismatch')
        used.append(metering(e['response'])[2])
        return e['response']
    checks = set()
    def oracle(file,dest,role):
        require(role=='public','Unexpected grade')
        checks.add(dest.name)
        r = row['public'][dest.name]
        require(r['source_sha256']==sha(file) and r.get('evaluation_role',role)==role,'Public grade mismatch')
        return r
    with TemporaryDirectory() as directory:
        d = Path(directory)
        task = row['task']
        inputs = row['initial']
        require(set(inputs)=={'spec.md',task['deliverable']} and row['limits']==dict(LIMITS,tests=task.get('public_tests',4)) and
                row['requested']==MODELS[row['provider']],'Unknown profile')
        files = {k:d/k for k in inputs}
        for k,p in files.items():
            require(p.parent==d and p.name==k,'Unsafe replay path')
            p.write_bytes(inputs[k].encode())
        session = start(d,task,files,oracle)
        stop = solve(session,row['provider'],send,clock=lambda:0)
        source = sha(session.out/'submission'/session.filename) if session.submitted else None
        terminal = row['terminal']
        summary = row['audit']
        require(digest(session.trace)==digest(row['trace']) and checks==set(row['public'])
                and len(used)==len(requests)==summary['requests'] and sum(used)==summary['reported_tokens']
                and (stop,session.tests,session.actions,session.submitted,source)==
                tuple(summary[k] for k in ('stop','tests','actions','submitted','source'))
                and terminal['category']==summary['category'] and terminal['reward']==summary['reward']
                and terminal.get('source_sha256')==source and terminal.get('evaluation_role','terminal')=='terminal'
                and summary['server_models']==sorted({v['response']['model'] for v in requests}),
                'Audit mismatch')
        if session.submitted:
            require(sha256(row['submission'].encode()).hexdigest()==source,'Final artifact mismatch')
        else:
            require('submission' not in row and terminal==dict(category='agent_incomplete',reward=None),
                    'Unsubmitted reward')


def analyze(row):
    replay(row)
    events = row['trace']
    tests = [x for x in events if x['executed'] and x['action']['tool']=='test']
    edits = [x for x in events if x['executed'] and x['action']['tool']=='edit']
    source = row['audit']['source']
    last_edit = edits[-1]['action_index'] if edits else 0
    seen = [x for x in tests if x['observation_delivered']]
    failures = [x for x in seen if x['observation']['status']=='FAIL']
    passes = [x for x in seen if x['observation']['status']=='PASS']
    matched = [x for x in tests if x['observation']['source_sha256']==source]
    strict = any(f['action_index']<last_edit<p['action_index'] and f['observation']['source_sha256']!=source
                 and p['observation']['source_sha256']==source for f in failures for p in passes)
    stats = Counter()
    for x in row['requests']:
        u = x['response']['usage']
        stats.update({k:u[k] for k in ('prompt_tokens','completion_tokens','prompt_cache_hit_tokens') if k in u})
    grades = [*row['public'].values(),row['terminal']]
    return dict(trial=row['trial'],task=row['task']['task_id'],provider=row['provider'],**row['audit'],
                **stats,seconds=row['seconds'],api_seconds=sum(x['seconds'] for x in row['requests']),
                first_test=tests[0]['observation']['status'] if tests else None,
                test_status=[x['observation']['status'] for x in tests],
                rejected=sum(not x['executed'] for x in events),
                edits=len(edits),distinct_edits=len({x['observation']['source_sha256'] for x in edits}),
                regression=any(a['action_index']<b['action_index'] for a in passes for b in failures),
                submitted_untested=bool(source and not matched),
                verified_repair=bool(strict and row['terminal']['reward']==1),
                training_compile_seconds=sum(x.get('compile_seconds',x.get('compile_wall_seconds',0)) for x in grades),
                training_simulation_seconds=sum(x.get('simulation_seconds',x.get('simulation_wall_seconds',0)) for x in grades))
