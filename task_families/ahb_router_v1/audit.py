"""Replay routed controls. A control qualification cannot open a task for sampling."""
import argparse
import json
import math
import re
import tempfile
from pathlib import Path

from environment.ahb_banked_admission_v1 import archive_check
from task_families.router_v3.toolchain import check, observed
from .campaign import ROOT, SOURCES, classify, conditions, materialize, read, sha
from .materials import input_rows, vector_text


def require(test, message):
    if not test:
        raise ValueError(message)


def check_log(log, positive):
    """A diagnostic alone cannot turn truncated or mixed failures into a witness."""
    errors = re.findall(r'^UVM_ERROR\s*:\s*(\d+)\s*$', log, re.M)
    fatals = re.findall(r'^UVM_FATAL\s*:\s*(\d+)\s*$', log, re.M)
    known = re.findall(r'^UVM_ERROR[^\n]*\[(PB_FUNCTION|PB_TIMING)\]', log, re.M)
    n = 0 if positive else 1
    require(errors==[str(n)] and fatals==['0'] and len(known)==n and 'PB_INFRA' not in log,
            'Unexpected or incomplete UVM results')
    if positive:
        require(re.findall(r'^PB_A2P_WAIT_BINS mask=(\w+)$',log,re.M)==['ff'],
                'Missing wait coverage')
        counts = re.findall(r'^PB_A2P_RESPONSE_IDENTITY addresses=(\d+)$',log,re.M)
        require(len(counts)==1 and int(counts[0])>=2,'Incomplete response contrast')


def audit(directory, config):
    d = Path(directory)
    files = archive_check(d)
    e = d/'evidence'
    q = e/'controls'
    pkg = e/'package'
    cfg = read(config)
    request = read(e/'request.json')
    job = read(d/'job.json')
    deployment = read(d/'deployment.json')
    design = read(e/'design.json')
    c = read(pkg/'contract.json')
    freeze = read(q/'freeze.json')
    result = read(q/'result.json')
    sources = {name:sha(ROOT/name) for name in SOURCES}
    require(job['status']=='finished' and job['exit_code']==0 and deployment['request']==request
            and deployment['config_sha256']==sha(config), 'Incomplete job or deployment mismatch')
    require(request['identity']==dict(role='routed_controls', design=sha(e/'design.json'), models=0)
            and request['module']=='task_families.ahb_router_v1.campaign'
            and request['args']==['package','config.json','controls','--max-seconds','1800'],
            'Execution does not match predeclared controls')
    require(read(e/'config.json')==read(q/'config.json')=={k:cfg[k] for k in ('eda_env_script','ahb','apb')},
            'Tool configuration mismatch')
    with tempfile.TemporaryDirectory() as tmp:
        bank = Path(tmp)/'bank'
        m = materialize(pkg,bank)
        builds = {n:sha(bank/n) for n in ('bank.sv','tb.sv')}
    expected = {**sources,'environment/durable_job.py':sha(ROOT/'environment/durable_job.py')}
    expected.update({'package/'+k:v for k,v in m['files'].items()})
    expected.update({k:sha(e/k) for k in ('package/manifest.json','config.json','design.json')})
    require(request['files']==expected and sha(d/'design.json')==sha(e/'design.json')
            and design['contract']==c and design['manifest']==sha(pkg/'manifest.json')
            and design['sources']==sources and design['models']==0 and design['max_compiles']==1
            and design['max_seconds']==1800 and design['concurrency']==1, 'Source or plan changed')
    require(freeze==dict(sources=sources,package_manifest_sha256=sha(pkg/'manifest.json'),
                         files=builds,environment_entry_sha256=cfg['environment_entry_sha256'],
                         only_positive=False) and all(sha(q/'bank'/k)==v for k,v in builds.items()),
            'Build not reproducible')
    require(result['complete'] is True and not result['admitted'] and not result['only_positive']
            and re.fullmatch('[0-9a-f]{64}',result['binary_sha256']), 'Missing complete control run')
    roles = [(i,x,phase,pipe,t) for i,x in enumerate(m['controls'])
             for phase,pipe,t in conditions(x,m['targets'])]
    require(len(roles)==len(result['rows'])==design['max_simulations']-2, 'Missing control condition')
    needed = {'request.json','design.json','config.json','controls/result.json','controls/config.json',
              'controls/freeze.json','controls/rotated.txt','controls/bank/bank.sv','controls/bank/tb.sv'}
    needed.update(k for k in expected if k.startswith('package/'))

    def replay(label,execution):
        file = q/(label+'.log')
        needed.add(str(file.relative_to(e)))
        require(sha(file)==execution['log_sha256'] and math.isfinite(execution['wall_seconds'])
                and execution['wall_seconds']>0, 'Missing execution evidence')
        return file.read_text(errors='replace')

    replay('compile',result['compile'])
    require(result['compile']['exit_code']==0,'Compile failure')
    summary = []
    toolchain = None
    for row,(i,x,phase,pipe,t) in zip(result['rows'],roles):
        label = 'control-%d-reset-%d-pipeline-%d-target-%d'%(i,phase,pipe,t)
        execution = row['execution']
        log = replay(label,execution)
        check_log(log,x['positive'])
        current = observed(log)
        check(current,cfg['toolchain'])
        require(toolchain in (None,current) and execution['exit_code']==0,'Abnormal exit or mixed runtime')
        toolchain = current
        v = classify(log,0,c,input_rows(c,t),phase,pipe,t,i)
        require(row==dict(index=i,name=x['name'],positive=x['positive'],source_sha256=x['source_sha256'],
                          reset_phase=phase,pipeline=pipe,reset_target=t,label=label,execution=execution,verdict=v)
                and v['reward']==int(x['positive']), 'Wrong control identity, scenario or verdict')
        if not x['positive']:
            require(matches(x['fault'],v), 'Wrong negative-control witness: '+str(v))
        summary.append(dict(name=x['name'],source_sha256=x['source_sha256'],phase=phase,pipeline=pipe,
                            reset_target=t,execution=execution,verdict=v))
    rotated = input_rows(c)
    for item in rotated:
        if item['apb']:
            item['target']=(item['target']+1)%m['targets']
    require((q/'rotated.txt').read_text()==vector_text(rotated),'Wrong oracle challenge')
    challenges = result['challenges']
    require(len(challenges)==2,'Missing independent challenges')
    for row,(label,marker) in zip(challenges,[
            ('common_error','Routing oracle disagrees with independent aperture anchor'),
            ('invalid_selector','PB_INFRA invalid control')]):
        log = replay(label,row['execution'])
        require(row['label']==label and row['rejected'] is True and marker in log and
                'PB_INFRA' in log and 'PB_A2P_DONE' not in log and row['execution']['exit_code'] not in (124,137),
                'Challenge not rejected')
        if label=='common_error':
            wrong = next(i for i,x in enumerate(m['controls']) if x['fault']==1)
            require(re.findall(r'^PB_CONTROL selected=(\d+)$',log,re.M)==[str(wrong)],'Wrong challenge control')
    require(needed<=files,'Missing archived evidence')
    return dict(schema='ahb-router-functional-evidence-v1',contract=c,admitted=False,
                controls_verified=True,requests=m['requests'],manifest_sha256=sha(pkg/'manifest.json'),
                archive_sha256=sha(d/'evidence.tgz'),design_sha256=sha(e/'design.json'),
                sources=sources,toolchain=toolchain,vip_configured=cfg['toolchain']['vip'],
                compile=result['compile'],binary_sha256=result['binary_sha256'],rows=summary,
                challenges=challenges,wall_seconds=result['wall_seconds'],
                simulation_seconds=sum(x['execution']['wall_seconds'] for x in summary+challenges))


def matches(fault, verdict):
    selection = 'Wrong, multiple or unowned APB target selection'
    witnesses = {1:selection,2:selection,3:'APB mapping mismatch',4:'APB access continuity or stability',
                 5:selection,6:'APB mapping mismatch',7:'Reset failed to cancel interface state',
                 8:selection,9:'Wrong number of APB completions',10:'AHB read data mismatch'}
    category = 'protocol_timing_error' if fault in (4,7) else 'transaction_functional_error'
    return verdict['category']==category and verdict.get('diagnostic','').startswith(witnesses[fault])


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory')
    parser.add_argument('config')
    args = parser.parse_args()
    print(json.dumps(audit(args.directory,args.config),indent=2))
