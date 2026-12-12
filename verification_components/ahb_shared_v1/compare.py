"""Matched per-instance banks versus one cross-instance compilation.

Every control and scenario runs twice. Selectors are additionally challenged.
This is method qualification only, not new instance admission or terminal RL
reward. Historical source files and evidence remain unchanged.
"""
import argparse,json,re,shlex,shutil,subprocess,tempfile,time
from pathlib import Path
from .materialize import materialize
from verification_components.ahb_build_v1.compare import SOURCES as OLD_SOURCES,conditions
from task_families.ahb_to_apb_v1.instance_controls import run as separate_run,audit as separate_audit,read,save
from task_families.ahb_to_apb_v1.campaign import classify
from task_families.ahb_to_apb_v1.grade_results import simulation_result
from task_families.ahb_to_apb_v1.control_bank import sha
from task_families.router_v3.toolchain import observed
ROOT=Path(__file__).resolve().parents[2]
SOURCES=sorted(set(OLD_SOURCES+['verification_components/ahb_shared_v1/'+x for x in ('__init__.py','materialize.py','compare.py')]))


def inputs(plan):
    if plan.get('schema')!='ahb-cross-instance-comparison-v1' or plan.get('sources')!={n:sha(ROOT/n) for n in SOURCES}:raise ValueError('Frozen method sources differ')
    if plan.get('order') not in (['separate','shared'],['shared','separate']) or type(plan.get('max_seconds'))!=int or not 600<=plan['max_seconds']<=3600:raise ValueError('Bounded ordered comparison required')
    items=[]
    for x in plan['instances']:
        if set(x)!={'package','input','manifest_sha256','input_sha256'} or sha(Path(x['package'])/'manifest.json')!=x['manifest_sha256'] or sha(x['input'])!=x['input_sha256']:raise ValueError('Instance identity changed')
        items.append(dict(package=x['package'],input=read(x['input'])))
    return items


def select_bank(m,row):
    # Original fault-specific classifier receives the selected contract counts.
    return dict(m['instances'][row['instance']]['bank'],rows=m['rows'])


def shared(items,config,out,max_seconds):
    out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False);m=materialize(items,out/'bank');work=out/'build';work.mkdir();started=time.monotonic()
    save(out/'config.json',config)
    frozen=dict(sources={n:sha(ROOT/n) for n in SOURCES},bank_sha256=sha(out/'bank/manifest.json'),config_sha256=sha(out/'config.json'),environment_entry_sha256=sha(config['eda_env_script']))
    save(out/'freeze.json',frozen);r=dict(schema='ahb-cross-instance-execution-v1',rows=[],selector_checks=[],complete=False,admitted=False)
    def persist():r['wall_seconds']=time.monotonic()-started;save(out/'result.json',r)
    def execute(label,args,limit):
        if time.monotonic()-started>=max_seconds:raise TimeoutError('Frozen execution bound exhausted')
        if frozen['sources']!={n:sha(ROOT/n) for n in SOURCES} or sha(config['eda_env_script'])!=frozen['environment_entry_sha256'] or any(sha(out/'bank'/n)!=h for n,h in m['files'].items()):raise ValueError('Execution dependency changed')
        if r.get('binary_sha256') and sha(work/'simv')!=r['binary_sha256']:raise ValueError('Executable identity changed')
        limit=min(limit,max(1,int(max_seconds-(time.monotonic()-started))))
        cmd='source '+shlex.quote(config['eda_env_script'])+' || exit 125; ulimit -v 4194304; exec '+' '.join(shlex.quote(str(a)) for a in ['timeout','-k','10',limit]+args)
        t=time.monotonic()
        with (out/(label+'.log')).open('wb') as log:
            try:p=subprocess.run(['/bin/bash','-lc',cmd],cwd=str(work),stdout=log,stderr=subprocess.STDOUT,timeout=limit+20);rc=p.returncode
            except subprocess.TimeoutExpired:rc=124
        return dict(exit_code=rc,wall_seconds=time.monotonic()-t,log_sha256=sha(out/(label+'.log')))
    if set(config)!={'eda_env_script','ahb','apb'}:raise ValueError('Exact trusted tool configuration required')
    if shutil.disk_usage(out).free<4*1024**3:raise RuntimeError('Insufficient disk')
    args=['vcs','-full64','-sverilog','-ntb_opts','uvm','-timescale=1ns/1ps','+define+UVM_DISABLE_AUTO_ITEM_RECORDING','+define+UVM_PACKER_MAX_BYTES=1500000','+define+SVT_APB_MAX_DATA_WIDTH=32','+define+SVT_APB_MAX_ADDR_WIDTH=32','+define+SVT_APB_MAX_NUM_SLAVES_1']
    for role in ('ahb','apb'):
        for folder in ('include/sverilog','src/sverilog/vcs'):args.append('+incdir+'+str(Path(config[role])/folder))
    args +=[str(out/'bank/bank.sv'),str(out/'bank/tb.sv'),'-top','tb','-o','simv']
    persist();r['compile']=execute('compile',args,600);persist()
    if r['compile']['exit_code']:return r
    r['binary_sha256']=sha(work/'simv');persist()
    for row in m['rows']:
        i=row['index'];inst=row['instance'];value=items[inst]['input']
        for phase,pipeline in conditions(row):
            label='control-%d-reset-%d-pipeline-%d'%(i,phase,pipeline)
            a=[str(work/'simv'),'+UVM_VERBOSITY=UVM_LOW','+UVM_MAX_QUIT_COUNT=1','+vectors='+str(out/'bank'/('vectors-%d.txt'%inst)),'+control=%d'%i,'+instance=%d'%inst,'+reset_phase=%d'%phase,'+pipeline=%d'%pipeline]
            e=execute(label,a,120);log=(out/(label+'.log')).read_text(errors='replace')
            c=classify(log,e['exit_code'],select_bank(m,row),i,phase,pipeline);v=simulation_result(log,e['exit_code'],value,phase,pipeline)
            identity=re.findall(r'^PB_INSTANCE selected=(\d+) requests=(\d+)$',log,re.M)==[(str(inst),str(len(value['vectors'])))]
            r['rows'].append(dict(instance=inst,index=i,name=row['name'],source_sha256=row['source_sha256'],reset_phase=phase,pipeline=pipeline,label=label,execution=e,control_outcome=c,verdict=v,instance_identity=identity));persist()
            print(json.dumps(dict(instance=inst,control=row['name'],phase=phase,pipeline=pipeline,expected=c['expected'],identity=identity)),flush=True)
            if not identity or not c['expected'] or v['reward']!=int(row['positive']):return r
    first_second=next(x['index'] for x in m['rows'] if x['instance']==1)
    for label,selectors in [('missing-instance',['+control=0']),('invalid-instance',['+control=0','+instance=999']),('cross-instance-control',['+control=%d'%first_second,'+instance=0'])]:
        e=execute(label,[str(work/'simv'),'+UVM_VERBOSITY=UVM_LOW','+vectors='+str(out/'bank/vectors-0.txt')]+selectors,30)
        log=(out/(label+'.log')).read_text(errors='replace');valid='PB_INFRA' in log and 'PB_A2P_DONE' not in log and e['exit_code'] not in (124,137)
        r['selector_checks'].append(dict(label=label,execution=e,rejected_as_infrastructure=valid));persist()
        if not valid:return r
    r['complete']=True;persist();return r


def audit_shared(items,out):
    out=Path(out);m=read(out/'bank/manifest.json');r=read(out/'result.json');f=read(out/'freeze.json')
    with tempfile.TemporaryDirectory() as tmp:expected=materialize(items,Path(tmp)/'bank')
    if m!=expected or any(sha(out/'bank'/n)!=h for n,h in m['files'].items()):raise ValueError('Materialized inputs differ')
    if f['sources']!={n:sha(ROOT/n) for n in SOURCES} or f['bank_sha256']!=sha(out/'bank/manifest.json') or f['config_sha256']!=sha(out/'config.json'):raise ValueError('Actual freeze differs')
    if r.get('schema')!='ahb-cross-instance-execution-v1' or r.get('complete') is not True or r['compile']['exit_code'] or r['compile']['log_sha256']!=sha(out/'compile.log') or not re.fullmatch('[a-f0-9]{64}',r.get('binary_sha256','')):raise ValueError('Incomplete compilation/execution')
    wanted=[(row,a,b) for row in m['rows'] for a,b in conditions(row)]
    if len(r['rows'])!=len(wanted):raise ValueError('Incomplete control obligations')
    rows=[];toolchain=None
    for actual,(row,phase,pipeline) in zip(r['rows'],wanted):
        label='control-%d-reset-%d-pipeline-%d'%(row['index'],phase,pipeline);p=out/(label+'.log');log=p.read_text(errors='replace');e=actual['execution'];inst=row['instance'];value=items[inst]['input']
        if (actual['instance'],actual['index'],actual['name'],actual['source_sha256'],actual['reset_phase'],actual['pipeline'],actual['label'])!=(inst,row['index'],row['name'],row['source_sha256'],phase,pipeline,label) or e['log_sha256']!=sha(p):raise ValueError('Selected execution identity differs')
        if re.findall(r'^PB_INSTANCE selected=(\d+) requests=(\d+)$',log,re.M)!=[(str(inst),str(len(value['vectors'])))] or actual['instance_identity'] is not True:raise ValueError('Selected contract activity differs')
        c=classify(log,e['exit_code'],select_bank(m,row),row['index'],phase,pipeline);v=simulation_result(log,e['exit_code'],value,phase,pipeline)
        if c!=actual['control_outcome'] or v!=actual['verdict'] or not c['expected'] or v['reward']!=int(row['positive']):raise ValueError('Actual predicate differs')
        current=observed(log)
        if toolchain is not None and toolchain!=current:raise ValueError('Toolchain varies')
        toolchain=current;rows.append(dict(instance=inst,name=row['name'],source_sha256=row['source_sha256'],reset_phase=phase,pipeline=pipeline,verdict=v))
    if [x['label'] for x in r['selector_checks']]!=['missing-instance','invalid-instance','cross-instance-control']:raise ValueError('Missing selector challenges')
    for x in r['selector_checks']:
        p=out/(x['label']+'.log');log=p.read_text(errors='replace')
        valid='PB_INFRA' in log and 'PB_A2P_DONE' not in log and x['execution']['exit_code'] not in (124,137)
        if sha(p)!=x['execution']['log_sha256'] or not valid or x['rejected_as_infrastructure'] is not True:raise ValueError('Selector evidence differs')
    return dict(rows=rows,observed_toolchain=toolchain,compile_count=1,simulation_count=len(rows),selector_simulations=len(r['selector_checks']),compile_seconds=r['compile']['wall_seconds'],simulation_seconds=sum(x['execution']['wall_seconds'] for x in r['rows']),selector_seconds=sum(x['execution']['wall_seconds'] for x in r['selector_checks']),wall_seconds=r['wall_seconds'])


def audit(planfile,out):
    plan=read(planfile);items=inputs(plan);out=Path(out);shared_result=audit_shared(items,out/'shared');baseline=[];rows=[]
    for i,item in enumerate(items):
        d=out/('separate-%d'%i);a=separate_audit(item['package'],d)
        if read(d/'bank/input.json')!=item['input'] or read(d/'config.json')!=read(out/'shared/config.json') or read(d/'freeze.json')['environment_entry_sha256']!=read(out/'shared/freeze.json')['environment_entry_sha256'] or a['observed_toolchain']!=shared_result['observed_toolchain']:raise ValueError('Matched configuration or input differs')
        raw=read(d/'controls/result.json');baseline.append(dict(compile_seconds=a['compile_seconds'],simulation_seconds=sum(x['wall_seconds'] for x in raw['rows']),wall_seconds=a['wall_seconds']))
        rows += [dict({k:v for k,v in r.items() if k!='log_sha256'},instance=i) for r in a['rows']]
    if rows!=shared_result['rows']:raise ValueError('Same work produced different verdict/activity')
    return dict(schema='ahb-cross-instance-comparison-result-v1',matched=True,admitted=False,instances=len(items),scenario_pairs=len(rows),control_implementations=len(read(out/'shared/bank/manifest.json')['rows']),
        shared=shared_result,separate=dict(compile_count=len(items),simulation_count=len(rows),**{k:sum(x[k] for x in baseline) for k in ('compile_seconds','simulation_seconds','wall_seconds')}),
        scope='Closed canonical controls only. All original scenarios rerun. Not a cache for arbitrary RTL and not instance admission.')


def run(planfile,configfile,out):
    plan=read(planfile);items=inputs(plan);config=read(configfile);out=Path(out);out.mkdir(parents=True,exist_ok=False);start=time.monotonic()
    save(out/'plan.json',plan)
    for mode in plan['order']:
        if time.monotonic()-start>=plan['max_seconds']:raise TimeoutError('Plan time bound exhausted')
        if mode=='shared':
            if not shared(items,config,out/'shared',plan['max_seconds']-(time.monotonic()-start))['complete']:raise RuntimeError('Shared execution did not qualify')
        else:
            for i,item in enumerate(items):
                if time.monotonic()-start>=plan['max_seconds']:raise TimeoutError('Plan time bound exhausted')
                if not separate_run(item['package'],item['input'],config,out/('separate-%d'%i)):raise RuntimeError('Separate baseline failed')
    result=audit(planfile,out);save(out/'result.json',result);return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['run','audit']);p.add_argument('plan');p.add_argument('out');p.add_argument('--config');a=p.parse_args()
    result=run(a.plan,a.config,a.out) if a.command=='run' else audit(a.plan,a.out)
    print(json.dumps(dict(matched=result['matched'],scenario_pairs=result['scenario_pairs'],admitted=False)))
