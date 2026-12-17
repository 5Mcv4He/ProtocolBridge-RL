"""Reconstruct interrupted public simulation attempts. Never infer a submission or a verdict."""
from pathlib import Path
from tempfile import TemporaryDirectory
from research.cross_model_v1 import campaign as c, episode, exchange
from research.cross_model_v1.episode import read, sha
from research.cross_model_v1.transport import require, MODELS, digest, metering, solve


def replay(task, files, provider, send, grade, trace):
    with TemporaryDirectory() as temp:
        s=episode.start(Path(temp),task,files,grade)
        try:
            solve(s,provider,send,clock=lambda:0)
        except RuntimeError as exc:
            if str(exc)!='Public grader unavailable':
                raise
        else:
            raise ValueError('No public grader interruption')
        require(s.trace==trace and not s.submitted and trace and trace[-1]['executed']
                and trace[-1]['action']['tool']=='test' and not trace[-1]['observation_delivered']
                and trace[-1]['observation']['status']=='ENV_ERROR'
                and trace[-1]['observation']['category'] in ('infrastructure_timeout','infrastructure_error','test_timeout')
                and sha(s.work/s.filename)==trace[-1]['observation']['source_sha256'],
                'Not a public grader interruption')
        return sha(s.work/s.filename)


def audit(d,slot,row,policy,bundle,checked,rate_log=None):
    h=sha(policy)
    setting=read(policy)
    provider=slot['provider']
    if rate_log:
        from research import cross_model_rate as rate
        missing = rate.review(d,rate_log)
        category = rate.service_status(missing)
        error = 'HTTPError' if category=='provider_rate_limit' else 'TimeoutError'
    else:
        error = 'RuntimeError'
    plan=read(d/'plan.json')
    require(c.inspect_trial(d,slot,h)=='review_required'
            and read(d/'slot.json')==dict(slot=slot,policy=h)
            and plan==dict(inputs=row,profile=sha(bundle),budget=setting['providers'][provider])
            and read(d/'review-required.json')['error']==error
            and not any((d/k).exists() for k in ('stop.json','session/submission','result.json',
                                                  'reserved.json','terminal.json','completion.json')),
            'Unexpected interruption scope')
    task,files,grader,verify=c.adapters.select(row,read(bundle),checked)
    require(sha(files['spec.md'])==row['spec'] and sha(files[row['file']])==row['initial']
            and row['task_id']==task['task_id']==slot['task'],'Wrong material')
    responses=[]
    public={}
    calls=[]
    trace=read(d/'session/trace.json')
    def send(i,body,timeout):
        event=read(d/f'api-{i:02d}.json')
        response=event['response']
        require(digest(body)==digest(event['request']) and response['model']==MODELS[provider]
                and event['ended']>=event['started']>0,'Unresolved service request')
        metering(response)
        m={k:response[k] for k in ('model','system_fingerprint','created','choices','usage') if k in response}
        m['id']=digest(response['id'])
        responses.append(m)
        calls.append(dict(request=digest(body),started=event['started'],seconds=event['ended']-event['started'],response=m))
        return response
    def grade(file,dest,role):
        require(role=='public','Unexpected terminal grade')
        path=d/'session'/dest.name
        last = dest.name=='public-%02d'%trace[-1]['action_index']
        category = trace[-1]['observation'].get('category')
        router_stop = last and category=='infrastructure_error' and row.get('domain')=='x2p_three_target_router_v5'
        if router_stop:
            raw = router_interruption(path, grader, sha(file))
        elif last and category in ('infrastructure_timeout','test_timeout'):
            raw = timeout_receipt(path,grader,role)
        else:
            raw = verify(grader,path,role,sha(file))
        require(raw['source_sha256']==sha(file),'Candidate mismatch')
        if raw['category']=='infrastructure_error' and not router_stop:
            child=path/'reference'
            reference=read(child/'result.json')
            require(task['task_id'] in ('x2p_stimulus_timing_v1','x2p_stimulus_mapping_v1')
                    and raw['reward'] is None and len(raw['controls'])==1
                    and raw['controls'][0]['control']=='reference'
                    and raw['controls'][0]['result_sha256']==sha(child/'result.json')
                    and reference['source_sha256']==sha(child/'bridge.sv')==raw['control_bank_sha256']
                    and reference['reason']=='RuntimeError: Build copy failed'
                    and reference['reward'] is None and not reference['cases']
                    and not reference['verdict_determinate'], 'Unconfirmed build interruption')
        public[dest.name]=exchange.receipt(raw)
        if raw['category']=='infrastructure_timeout':
            require(raw['reward'] is None and raw['compile']['exit_code']==0
                    and raw['runs'][-1]['execution']['exit_code'] in (124,137),'Unconfirmed simulation timeout')
        return raw
    metadata={}
    if rate_log:
        metadata['refused' if error=='HTTPError' else 'unanswered'] = missing
        candidate=rate.replay(task,files,provider,send,grade,trace,missing)
    else:
        candidate=replay(task,files,provider,send,grade,trace)
    require(candidate==sha(d/'work'/task['deliverable']) and len(responses)+len(metadata)==len(list(d.glob('api-*.json')))
            and len(responses)>0 and len({r['id'] for r in responses})==len(responses),'Incomplete raw history')
    return dict(schema='public-simulation-interruption-v1',trial=slot['trial'],policy=h,
                task=task,provider=provider,plan=sha(d/'plan.json'),initial={k:p.read_bytes().decode() for k,p in files.items()},
                trace=trace,public=public,requests=calls,submitted=False,reward=None,candidate=candidate,
                receipt=digest(c.evidence_files(d)),category=(category if rate_log else trace[-1]['observation']['category']),**metadata)


def timeout_receipt(folder, backend, role):
    """Same provenance as task_pool_v13, exclusively for the grader's exit 2 path."""
    from environment.task_pool_v13 import (consumer, archive_check, MODULE, EXECUTION_FILES,
                                          EXTRA, audit as check_grade, toolchain)
    require(role in ('public','terminal','heldout'), 'Unknown timeout role')
    backend.check()
    evidence = folder/'evidence'
    source = sha(folder/'candidate.sv')
    if consumer.source_policy((folder/'candidate.sv').read_text()) is not None:
        raise ValueError('Unexpected rejected source')
    archived = archive_check(folder)
    required = {str(f.relative_to(evidence)) for f in evidence.rglob('*') if f.is_file()}
    request = read(evidence/'request.json')
    job = read(folder/'job.json')
    if (required != archived or job['status'] != 'finished' or job['exit_code'] != 2
            or request != read(folder/'deployment.json')['request']
            or request['identity'] != backend.identity(role, source) or request['module'] != MODULE
            or any(request['files'][k]!=backend.sources[k] for k in EXECUTION_FILES+EXTRA)
            or any(sha(evidence/n)!=request['files'][n] for n in
                   ('config.json','input.json','candidate.sv','contract.json'))
            or sha(evidence/'candidate.sv') != source
            or sha(evidence/'input.json') != backend.input_sha256[role]
            or sha(evidence/'contract.json') != sha(backend.package/'contract.json')
            or read(evidence/'config.json') != {k:backend.cfg[k] for k in ('eda_env_script','ahb','apb')}):
        raise ValueError('Grade provenance changed')
    raw = read(evidence/'grade/result.json')
    checked = check_grade(evidence/'grade',backend.contract,read(backend.inputs[role]),source)
    toolchain(checked['toolchain'],backend.cfg['toolchain'])
    replay = dict(raw,package_manifest_sha256=backend.manifest_sha256,
                  input_sha256=backend.input_sha256[role],evidence_sha256=sha(folder/'evidence.tgz'),
                  audit=checked)
    if replay.get('evaluation_role')!=role or replay != read(folder/'result.json') or raw['inputs']['environment_entry'] != backend.cfg['environment_entry_sha256']:
        raise ValueError('Adapter differs from independent grade')
    confirm_timeout(replay, evidence/'grade')
    return replay


def confirm_timeout(replay, folder):
    """Separate OS timeout from an in-simulation watchdog after the full grade audit."""
    import re
    require(replay['reward'] is None and replay['verification_complete'] is False
            and replay['compile']['exit_code']==0 and replay['runs'], 'Not an incomplete simulation')
    last = replay['runs'][-1]
    if replay['category']=='infrastructure_timeout':
        require(last['execution']['exit_code']==124, 'Unconfirmed timeout')
        return
    require(replay['category']=='test_timeout' and last['execution']['exit_code']==0
            and last['verdict']==dict(reward=None, category='test_timeout', verification_complete=False)
            and all(r['verdict']['reward']==1 for r in replay['runs'][:-1])
            and re.fullmatch(r'sim-reset-[0-9]+-pipeline-[01]', last['label']), 'Unconfirmed watchdog')
    log = folder/(last['label']+'.log')
    text = log.read_text(errors='replace')
    require(sha(log)==last['execution']['log_sha256']
            and len(re.findall(r'^PB_A2P_TIMEOUT accepted=[0-9]+ completed=[0-9]+$',text,re.M))==1
            and not re.search(r'^PB_A2P_DONE|^PB_INFRA',text,re.M), 'Ambiguous watchdog evidence')



def router_prefix(result, cases):
    """Accept evidence of an interrupted transfer only. No functional verdict."""
    runs = result['cases']
    require(result['public'] is True and result['reward'] is None
            and result['verification_complete'] is False and result['verdict_determinate'] is False
            and result['category']=='infrastructure_error' and result['reason'].startswith("TimeoutExpired: Command '['ssh', ")
            and result['compile_exit']==0 and not result.get('compile_reused')
            and result['required_cases']==[c['name'] for c in cases]
            and 0<len(runs)<len(cases) and len(set(result['required_cases']))==len(cases)
            and all(v['name']==c['name'] and v['reward']==1 and v['category']=='pass'
                    and v['simulation_exit']==0 for v,c in zip(runs,cases)),
            'Not a successful public prefix followed by a transport timeout')
    return cases[len(runs)]


def router_interruption(path, b, source):
    """Recheck actual returned router logs. Never supply a missing simulator exit code."""
    import hashlib
    import json
    import subprocess
    import sys
    from research.cross_model_v1 import router_audit as audit
    b.check()
    r = read(path/'result.json')
    cases = read(b.inputs['public'])
    pending = router_prefix(r,cases)
    meta = read(path/'adapter-provenance.json')
    require(meta['evaluation_role']=='public' and meta['input_seed']==b.seeds['public']
            and meta['package_manifest_sha256']==b.manifest_sha256
            and meta['frozen_input_sha256']==b.input_sha256['public']==sha(b.inputs['public'])
            and read(path/'cases.json')==cases and sha(path/'cases.json')==r['suite_sha256']
            and sha(path/'bridge.sv')==source==r['source_sha256'], 'Unbound router interruption')
    cfg = read(b.config)
    base = b.package/'verifier/task002'
    inputs = read(path/'runtime.json')['inputs']
    expected = {p.name:sha(p) for p in base.glob('*.sv')}
    config = {k:v for k,v in cfg.items() if k not in ('variant','remote_root')}
    expected.update(candidate=source,campaign=sha(base/'campaign.py'),
                    build_configuration=hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest())
    require(set(inputs)==set(expected)|{'environment_entry'} and expected.items()<=inputs.items()
            and dict(read(path/'runtime.json'),execution_adapter='router-deployment-v1')==read(path/'backend.json'),
            'Changed router execution')
    runs = r['cases']
    require({f.name for f in path.iterdir() if f.is_dir()}=={c['name'] for c in cases[:len(runs)+1]},
            'Extra or missing router cases')
    for c in cases[:len(runs)+1]:
        loc = path/c['name']
        lines = ''.join('%d %08x %08x %x %d %d %d %d %d %d %d\n'%tuple(row) for row in c['rows'])
        require((loc/'vectors.txt').read_text()==lines, 'Unbound router input')
        if c==pending:
            require({p.name for p in loc.iterdir()}=={'vectors.txt'}, 'Unexpected final receipt')
    for v in runs:
        loc = path/v['name']
        require(read(loc/'result.json')==v, 'Changed verdict')
        audit.check(audit.observed((loc/'simulation.log').read_text()),cfg['toolchain'])
    subprocess.run([sys.executable,'-I','-B','-c',audit.PARSER,str(path.resolve())],
                         cwd=b.package,check=True,timeout=60)
    return dict(r,**meta)
