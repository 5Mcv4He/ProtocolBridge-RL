"""Bounded equal-workload fresh/shared study, without granting admission.

Only canonical trusted register packages are accepted. Each simulation starts
anew. Fresh builds are removed after their process exits and evidence is saved;
the source, logs, backend binding and binary hash remain available for replay.
"""
import argparse, hashlib, json, re, shlex, shutil, subprocess, tempfile, time
from pathlib import Path
from task_families.apb_register_bank_v2.materialize import materialize
from task_families.apb_register_v2.generate import DEPENDENCIES, inputs, ROOT
from task_families.apb_register_v2.campaign import grade
from task_families.apb_register_v2.results import simulation_result
from task_families.apb_register_v2.grade_audit import audit as grade_audit
from task_families.apb_register_v1.verification import scenarios
from task_families.router_v3.toolchain import observed

SOURCES=sorted(set(DEPENDENCIES+tuple('task_families/apb_register_bank_v2/'+n for n in ('__init__.py','materialize.py'))+(
    'task_families/apb_register_v2/grade_audit.py','task_families/router_v3/toolchain.py',
    'verification_components/register_build_v2/__init__.py','verification_components/register_build_v2/study.py')))


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def save(p,x):
    p=Path(p);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,indent=2)+'\n');t.replace(p)
def accepted(x,positive):
    return x['reward']==1 and x['verification_complete'] is True if positive else x['reward']==0 and x['category'] in ('transaction_functional_error','protocol_timing_error')


def check(planfile,config):
    p=read(planfile)
    if (p.get('schema')!='register-matched-build-study-v2' or p['sources']!={n:sha(ROOT/n) for n in SOURCES}
            or p['config_sha256']!=sha(config) or p['order']!=['shared','fresh']
            or p['model_calls']!=0 or p['commercial_concurrency']!=1
            or type(p['max_seconds'])!=int or not 1800<=p['max_seconds']<=3600
            or not 1<=len(p['packages'])<=4 or p['invalid_selection_checks']!=['missing','negative','past_end']):
        raise ValueError('Unsupported or changed frozen comparison')
    total=0;ids=[]
    for row in p['packages']:
        c,m=inputs(row['path']);ids.append(c['task_id']);total+=len(m['references'])+len(m['negative_controls'])
        if sha(Path(row['path'])/'manifest.json')!=row['manifest_sha256']:raise ValueError('Changed package')
    if (len(set(ids))!=len(ids) or p['max_compiles']!=total+1 or p['max_simulations']!=2*total+3
            or total>48 or type(p['seed'])!=int or not 0<=p['seed']<2**31 or p['random_count']!=24):
        raise ValueError('Unbounded or inconsistent workload')
    return p


def run(planfile,config,out):
    p=check(planfile,config);cfg=read(config);out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False)
    start=time.monotonic();entry=Path(cfg['eda_env_script']);env_hash=sha(entry)
    m=materialize([x['path'] for x in p['packages']],out/'bank',p['seed'],p['random_count'])
    bank=out/'bank';build=bank/'build';build.mkdir();save(out/'freeze.json',dict(plan_sha256=sha(planfile),config_sha256=sha(config),environment_entry_sha256=env_hash))
    r=dict(schema='register-matched-build-results-v2',complete=False,shared=[],fresh=[],selection_checks=[],admitted=False)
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
        for row in m['rows']:
            guard();i=row['index'];d=out/('fresh-%d'%i)
            result=grade(row['contract'],bank/('sources/%d.sv'%i),d,config,p['seed'],p['random_count'])
            ok=accepted(result,row['positive']) and result.get('compile_exit')==0 and 'simulation_exit' in result
            r['fresh'].append(dict(index=i,source_sha256=row['source_sha256'],result=result,accepted=ok));checkpoint()
            print(json.dumps(dict(path='fresh',index=i,accepted=ok)),flush=True)
            if not ok:raise RuntimeError('Fresh control requires review')
            # grade() waited for both child processes. Only this completed
            # non-reusable build is removed, never sources/logs or old evidence.
            shutil.rmtree(d/'build');r['fresh'][-1]['completed_build_removed']=True;checkpoint()
        r['complete']=True
    except Exception as e:
        r['error_type']=type(e).__name__;raise
    finally:checkpoint()
    return r


def compare(planfile,config,out):
    p=check(planfile,config);out=Path(out);r=read(out/'result.json');bank=out/'bank';m=read(bank/'manifest.json');f=read(out/'freeze.json')
    if f['plan_sha256']!=sha(planfile) or f['config_sha256']!=sha(config) or not r['complete'] or r.get('error_type') or r['shared_compile_exit']!=0:
        raise ValueError('Incomplete paired execution')
    with tempfile.TemporaryDirectory() as temp:
        canonical=Path(temp)/'bank';materialize([x['path'] for x in p['packages']],canonical,p['seed'],p['random_count'])
        if read(canonical/'manifest.json')!=m or any(sha(bank/n)!=h for n,h in m['files'].items()):raise ValueError('Changed canonical bank')
    if len(r['fresh'])!=len(m['rows']) or len(r['shared'])!=len(m['rows']):raise ValueError('Missing controls')
    binding=read(bank/'backend.json')
    if (binding!=dict(manifest_sha256=sha(bank/'manifest.json'),config_sha256=sha(config),environment_entry_sha256=f['environment_entry_sha256'],binary_sha256=r['binary_sha256'],compile_log_sha256=sha(bank/'compile.log'))
            or sha(bank/'build/simv')!=r['binary_sha256']):raise ValueError('Shared compilation binding changed')
    rows=[];chains=[]
    for meta,a,b in zip(m['rows'],r['shared'],r['fresh']):
        i=meta['index'];c=meta['contract'];d=out/('fresh-%d'%i);fresh=read(d/'result.json')
        if a['index']!=i or b['index']!=i or b['result']!=fresh or a['source_sha256']!=meta['source_sha256'] or b['source_sha256']!=meta['source_sha256']:
            raise ValueError('Control/source identity mismatch')
        iv=dict(vectors=scenarios(c,p['seed'],p['random_count']))
        grade_audit(d,c,iv,meta['source_sha256'],sha(config),f['environment_entry_sha256'])
        if fresh.get('compile_exit')!=0 or fresh.get('simulation_exit')!=0 or a.get('simulation_exit')!=0 or not a['accepted'] or not b['accepted']:
            raise ValueError('Incomplete compilation/simulation is not control evidence')
        if sha(d/'vectors.txt')!=sha(bank/('vectors-%d.txt'%i)):raise ValueError('Workload differs')
        log=(bank/('simulation-%d.log'%i)).read_text()
        if re.findall(r'^PB_BANK_SELECTED index=(\d+)$',log,re.M)!=[str(i)]:raise ValueError('Actual selection differs')
        projected=simulation_result(log,a['simulation_exit'],meta['transfers'],meta['resets'],meta['transfers']*c['wait_cycles'],len(c['registers']))
        if a['outcome']!=projected or any(fresh.get(k)!=v for k,v in projected.items()) or not accepted(projected,meta['positive']):
            raise ValueError('Replayed verdict/activity differs')
        chain=observed(log)
        if chain!=observed((d/'simulation.log').read_text()):raise ValueError('Toolchain differs')
        chains.append(chain);rows.append(dict(index=i,task_id=c['task_id'],source=meta['source'],source_sha256=meta['source_sha256'],input_sha256=sha(d/'vectors.txt'),positive=meta['positive'],outcome=projected))
    if any(x!=chains[0] for x in chains):raise ValueError('Toolchain differs across controls')
    if [x['name'] for x in r['selection_checks']]!=p['invalid_selection_checks']:raise ValueError('Missing selection challenges')
    for x in r['selection_checks']:
        meta=m['rows'][0];c=meta['contract'];log=(bank/('selection-'+x['name']+'.log')).read_text()
        v=simulation_result(log,x['exit_code'],meta['transfers'],meta['resets'],meta['transfers']*c['wait_cycles'],len(c['registers']))
        if v!=x['outcome'] or v['reward'] is not None or v['category']!='infrastructure_error' or 'PB_INFRA' not in log:raise ValueError('Invalid selector classification')
    fresh_compile=sum(x['result']['compile_wall_seconds'] for x in r['fresh']);fresh_sim=sum(x['result']['simulation_wall_seconds'] for x in r['fresh'])
    shared_sim=sum(x['simulation_seconds'] for x in r['shared'])
    return dict(schema='register-matched-build-comparison-v2',matched=True,controls=len(rows),rows=rows,toolchain=chains[0],
        fresh_compiles=len(rows),shared_compiles=1,matched_simulations=2*len(rows),selection_error_simulations=3,
        fresh_compile_seconds=fresh_compile,shared_compile_seconds=r['shared_compile_seconds'],
        fresh_simulation_seconds=fresh_sim,shared_simulation_seconds=shared_sim,
        fresh_tool_seconds=fresh_compile+fresh_sim,shared_tool_seconds=r['shared_compile_seconds']+shared_sim,
        complete_study_seconds=r['wall_seconds'],selection_checks=r['selection_checks'],admission_granted=False,model_calls=0,
        limitations=['One fixed-order comparison; no stable throughput estimate.','Trusted complete control bank only; no arbitrary candidate cache.','No task or runtime admission inherited from cost equivalence.'])


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('command',choices=['run','compare'])
    for n in ('planfile','config','out'):a.add_argument(n)
    v=vars(a.parse_args());command=v.pop('command');print(json.dumps(globals()[command](**v),indent=2))
