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
    plan=read(d/'plan.json')
    require(c.inspect_trial(d,slot,h)=='review_required'
            and read(d/'slot.json')==dict(slot=slot,policy=h)
            and plan==dict(inputs=row,profile=sha(bundle),budget=setting['providers'][provider])
            and read(d/'review-required.json')['error']==('HTTPError' if rate_log else 'RuntimeError')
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
        raw=(timeout_receipt(path,grader,role) if trace[-1]['observation']['category'] in ('infrastructure_timeout','test_timeout')
             and dest.name=='public-%02d'%trace[-1]['action_index']
             else verify(grader,path,role,sha(file)))
        require(raw['source_sha256']==sha(file),'Candidate mismatch')
        if raw['category']=='infrastructure_error':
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
        from research import cross_model_rate as rate
        metadata['refused']=rate.review(d,rate_log)
        candidate=rate.replay(task,files,provider,send,grade,trace,metadata['refused'])
    else:
        candidate=replay(task,files,provider,send,grade,trace)
    require(candidate==sha(d/'work'/task['deliverable']) and len(responses)+len(metadata)==len(list(d.glob('api-*.json')))
            and len(responses)>0 and len({r['id'] for r in responses})==len(responses),'Incomplete raw history')
    return dict(schema='public-simulation-interruption-v1',trial=slot['trial'],policy=h,
                task=task,provider=provider,plan=sha(d/'plan.json'),initial={k:p.read_bytes().decode() for k,p in files.items()},
                trace=trace,public=public,requests=calls,submitted=False,reward=None,candidate=candidate,
                receipt=digest(c.evidence_files(d)),category=('provider_rate_limit' if rate_log else trace[-1]['observation']['category']),**metadata)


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
