"""Bounded bank-only execution with complete per-instance controls; no admission.

Only canonical trusted register packages are accepted. Each simulation starts
anew. This runner never reuses a prior executable or a prior scoring result.
Source, logs, backend binding and binary hash remain available for replay.
"""
import argparse, hashlib, json, re, shlex, shutil, subprocess, tempfile, time
from pathlib import Path
from task_families.apb_register_bank_v2.materialize import materialize
from task_families.apb_register_v2.generate import DEPENDENCIES, inputs, ROOT
from task_families.apb_register_v2.results import simulation_result
from task_families.router_v3.toolchain import observed

SOURCES=sorted(set(DEPENDENCIES+tuple('task_families/apb_register_bank_v2/'+n for n in ('__init__.py','materialize.py'))+(
    'task_families/apb_register_v2/grade_audit.py','task_families/router_v3/toolchain.py',
    'verification_components/register_build_v2/__init__.py','verification_components/register_build_v2/study.py',
    'verification_components/register_build_v2/bank.py')))


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def save(p,x):
    p=Path(p);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,indent=2)+'\n');t.replace(p)
def accepted(x,positive):
    return x['reward']==1 and x['verification_complete'] is True if positive else x['reward']==0 and x['category'] in ('transaction_functional_error','protocol_timing_error')


def packages(planfile,plan):
    base=Path(planfile).resolve().parent
    return [(base/row['path']).resolve() for row in plan['packages']]


def check(planfile,config):
    p=read(planfile)
    if (p.get('schema')!='register-control-bank-plan-v1' or p['sources']!={n:sha(ROOT/n) for n in SOURCES}
            or p['config_sha256']!=sha(config) or p['order']!=['shared']
            or p['model_calls']!=0 or p['commercial_concurrency']!=1
            or type(p['max_seconds'])!=int or not 1800<=p['max_seconds']<=3600
            or not 1<=len(p['packages'])<=4 or p['invalid_selection_checks']!=['missing','negative','past_end']):
        raise ValueError('Unsupported or changed frozen bank plan')
    total=0;ids=[]
    for row,path in zip(p['packages'],packages(planfile,p)):
        c,m=inputs(path);ids.append(c['task_id']);total+=len(m['references'])+len(m['negative_controls'])
        if sha(path/'manifest.json')!=row['manifest_sha256']:raise ValueError('Changed package')
    if (len(set(ids))!=len(ids) or p['max_compiles']!=1 or p['max_simulations']!=total+3
            or total>48 or type(p['seed'])!=int or not 0<=p['seed']<2**31 or p['random_count']!=24):
        raise ValueError('Unbounded or inconsistent workload')
    return p


def run(planfile,config,out):
    p=check(planfile,config);cfg=read(config);out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False)
    start=time.monotonic();entry=Path(cfg['eda_env_script']);env_hash=sha(entry)
    m=materialize(packages(planfile,p),out/'bank',p['seed'],p['random_count'])
    bank=out/'bank';build=bank/'build';build.mkdir();save(out/'freeze.json',dict(plan_sha256=sha(planfile),config_sha256=sha(config),environment_entry_sha256=env_hash))
    r=dict(schema='register-control-bank-results-v1',complete=False,shared=[],fresh=[],selection_checks=[],admitted=False)
    def checkpoint():
        r['wall_seconds']=time.monotonic()-start;save(out/'result.json',r)
    def guard():
        check(planfile,config)
        if sha(entry)!=env_hash or time.monotonic()-start+750>p['max_seconds'] or shutil.disk_usage(str(out)).free<4*1024**3:
            raise RuntimeError('Changed environment or remaining resource bound')
        if any(sha(bank/n)!=h for n,h in m['files'].items()):raise ValueError('Bank changed')
    def execute(argv,name,limit):
        guard();t=time.monotonic()
        cmd='source '+shlex.quote(str(entry))+' || exit 125; ulimit -v 4194304; ulimit -f 131072; exec '+' '.join(shlex.quote(str(v)) for v in ['timeout','-k','5',str(limit)]+argv)
        q=subprocess.run(['/bin/bash','-lc',cmd],cwd=str(build),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=limit+15)
        log=q.stdout.decode(errors='replace');(bank/(name+'.log')).write_text(log)
        return log,q.returncode,time.monotonic()-t
    try:
        vip=Path(cfg['apb_vip_root'])
        args=['vcs','-full64','-sverilog','-ntb_opts','uvm','-timescale=1ns/1ps',
              '+define+SVT_APB_MAX_DATA_WIDTH=32','+define+SVT_APB_MAX_ADDR_WIDTH=32',
              '+define+SVT_APB_MAX_NUM_SLAVES_1','+define+UVM_DISABLE_AUTO_ITEM_RECORDING',
              '+incdir+'+str(vip/'include/sverilog'),'+incdir+'+str(vip/'src/sverilog/vcs'),'+incdir+'+str(bank),
              str(bank/'candidate.sv'),str(bank/'tb.sv'),'-top','tb','-o','simv']
        _,rc,wall=execute(args,'compile',600);r.update(shared_compile_exit=rc,shared_compile_seconds=wall);checkpoint()
        if rc:raise RuntimeError('Shared compile incomplete; not a functional control result')
        binary=sha(build/'simv');r['binary_sha256']=binary
        save(bank/'backend.json',dict(manifest_sha256=sha(bank/'manifest.json'),config_sha256=sha(config),environment_entry_sha256=env_hash,binary_sha256=binary,compile_log_sha256=sha(bank/'compile.log')))
        for row in m['rows']:
            i=row['index'];c=row['contract'];guard()
            if sha(build/'simv')!=binary:raise ValueError('Compiled binary changed')
            log,rc,wall=execute([str(build/'simv'),'+UVM_VERBOSITY=UVM_NONE','+UVM_MAX_QUIT_COUNT=1','+bank='+str(i),'+vectors='+str(bank/('vectors-%d.txt'%i))],'simulation-%d'%i,120)
            result=simulation_result(log,rc,row['transfers'],row['resets'],row['transfers']*c['wait_cycles'],len(c['registers']))
            ok=accepted(result,row['positive']) and re.findall(r'^PB_BANK_SELECTED index=(\d+)$',log,re.M)==[str(i)]
            r['shared'].append(dict(index=i,source_sha256=row['source_sha256'],simulation_exit=rc,simulation_seconds=wall,outcome=result,accepted=ok));checkpoint()
            print(json.dumps(dict(path='shared',index=i,accepted=ok)),flush=True)
            if not ok:raise RuntimeError('Shared control requires review')
        # Selection errors are infrastructure, never successful negative RTL.
        for label,value in [('missing',None),('negative',-1),('past_end',len(m['rows']))]:
            args=[str(build/'simv'),'+vectors='+str(bank/'vectors-0.txt')]
            if value is not None:args.append('+bank='+str(value))
            log,rc,wall=execute(args,'selection-'+label,120)
            row=m['rows'][0];c=row['contract'];result=simulation_result(log,rc,row['transfers'],row['resets'],row['transfers']*c['wait_cycles'],len(c['registers']))
            if result['reward'] is not None or result['category']!='infrastructure_error' or 'PB_INFRA' not in log:raise ValueError('Invalid selection not rejected')
            r['selection_checks'].append(dict(name=label,exit_code=rc,seconds=wall,outcome=result));checkpoint()
        r['complete']=True
    except Exception as e:
        r['error_type']=type(e).__name__;raise
    finally:checkpoint()
    return r


def audit(planfile,config,out):
    p=check(planfile,config);out=Path(out);r=read(out/'result.json');bank=out/'bank';m=read(bank/'manifest.json');f=read(out/'freeze.json')
    if (r.get('schema')!='register-control-bank-results-v1' or not r.get('complete') or r.get('error_type')
            or r['shared_compile_exit']!=0 or r['fresh']!=[] or len(r['shared'])!=len(m['rows'])
            or f['plan_sha256']!=sha(planfile) or f['config_sha256']!=sha(config)):
        raise ValueError('Incomplete bank execution')
    with tempfile.TemporaryDirectory() as temp:
        expected=Path(temp)/'bank';materialize(packages(planfile,p),expected,p['seed'],p['random_count'])
        if read(expected/'manifest.json')!=m or any(sha(bank/n)!=h for n,h in m['files'].items()):raise ValueError('Canonical bank changed')
    binding=read(bank/'backend.json')
    if binding!=dict(manifest_sha256=sha(bank/'manifest.json'),config_sha256=sha(config),environment_entry_sha256=f['environment_entry_sha256'],binary_sha256=r['binary_sha256'],compile_log_sha256=sha(bank/'compile.log')):
        raise ValueError('Compilation identity differs')
    # Private transport may omit build directories. The executable is never
    # reused on recovery; its actual digest was checked before every run.
    rows=[];chains=[]
    for meta,a in zip(m['rows'],r['shared']):
        i=meta['index'];c=meta['contract'];log=(bank/('simulation-%d.log'%i)).read_text()
        if a['index']!=i or a['source_sha256']!=meta['source_sha256'] or a.get('simulation_exit')!=0 or a['accepted'] is not True:
            raise ValueError('Wrong control or missing actual simulation')
        if re.findall(r'^PB_BANK_SELECTED index=(\d+)$',log,re.M)!=[str(i)]:raise ValueError('Wrong actual selector')
        result=simulation_result(log,a['simulation_exit'],meta['transfers'],meta['resets'],meta['transfers']*c['wait_cycles'],len(c['registers']))
        if result!=a['outcome'] or not accepted(result,meta['positive']):raise ValueError('Functional controls do not satisfy contract')
        chains.append(observed(log));rows.append(dict(index=i,task_id=c['task_id'],source=meta['source'],source_sha256=meta['source_sha256'],input_sha256=sha(bank/('vectors-%d.txt'%i)),positive=meta['positive'],outcome=result))
    if any(c!=chains[0] for c in chains):raise ValueError('Mixed toolchains')
    if [x['name'] for x in r['selection_checks']]!=p['invalid_selection_checks']:raise ValueError('Missing selector challenges')
    meta=m['rows'][0];c=meta['contract']
    for x in r['selection_checks']:
        log=(bank/('selection-'+x['name']+'.log')).read_text()
        result=simulation_result(log,x['exit_code'],meta['transfers'],meta['resets'],meta['transfers']*c['wait_cycles'],len(c['registers']))
        if result!=x['outcome'] or result['reward'] is not None or result['category']!='infrastructure_error' or 'PB_INFRA' not in log:
            raise ValueError('Invalid selector attributed to a design')
    return dict(schema='register-control-bank-audit-v1',complete=True,rows=rows,controls=len(rows),toolchain=chains[0],
        environment_entry_sha256=f['environment_entry_sha256'],actual_compiles=1,actual_simulations=len(rows)+3,
        compile_seconds=r['shared_compile_seconds'],simulation_seconds=sum(x['simulation_seconds'] for x in r['shared'])+sum(x['seconds'] for x in r['selection_checks']),
        wall_seconds=r['wall_seconds'],source_bound=True,admitted=False)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['run','audit'])
    for n in ('planfile','config','out'):p.add_argument(n)
    a=vars(p.parse_args());command=a.pop('command');print(json.dumps(globals()[command](**a),indent=2))

