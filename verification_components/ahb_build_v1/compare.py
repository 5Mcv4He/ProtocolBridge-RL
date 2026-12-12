"""Equal-obligation AHB control builds: isolated candidates versus closed bank.

Uses unchanged contracts, industrial checker and classification. Baseline adds
only a literal control-identity diagnostic to the checker, never a DUT wrapper.
All actual scenario runs are repeated; no stored verdict substitutes execution.
"""
import argparse,json,re,shlex,shutil,subprocess,tempfile,time
from pathlib import Path
from task_families.ahb_to_apb_v1.instance_controls import build,run as shared_run,audit as shared_audit,SOURCES as FAMILY_SOURCES,AUX_SOURCES
from task_families.ahb_to_apb_v1.campaign import classify
from task_families.ahb_to_apb_v1.grade_results import simulation_result
from task_families.ahb_to_apb_v1.grade_tb import render
from task_families.ahb_to_apb_v1.grade_inputs import validate_input,vector_text
from task_families.router_v3.toolchain import observed,check as check_toolchain
ROOT=Path(__file__).resolve().parents[2]
SOURCES=sorted(set(['task_families/ahb_to_apb_v1/'+n for n in FAMILY_SOURCES]+list(AUX_SOURCES)+[
    'verification_components/ahb_build_v1/__init__.py','verification_components/ahb_build_v1/compare.py']))


def sha(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read(p):return json.loads(Path(p).read_text())


def save(p,v):
    p=Path(p);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(v,indent=2)+'\n');tmp.replace(p)


def conditions(row):
    if row['positive']:return ((0,0),(1,0),(2,0),(3,0),(0,1))
    return {11:((3,0),),7:((2,0),),8:((0,1),)}.get(row['fault'],((0,0),))


def fresh_checker(value,index):
    if type(index)!=int or not 0<=index<16:raise ValueError('Bounded literal control identity required')
    text=render(len(value['vectors']))
    anchor='module tb;'
    if text.count(anchor)!=1:raise ValueError('Expected exactly one checker module')
    return text.replace(anchor,anchor+'\n initial $display("PB_CONTROL selected=%0d",'+str(index)+');',1)


def freeze(package,value,config):
    package=Path(package);validate_input(read(package/'contract.json'),value)
    with tempfile.TemporaryDirectory() as tmp:bank=build(package,value,Path(tmp)/'bank')
    if set(config)!={'eda_env_script','ahb','apb'}:raise ValueError('Exact trusted configuration required')
    return dict(schema='ahb-matched-build-freeze-v1',package_manifest_sha256=sha(package/'manifest.json'),
                sources={n:sha(ROOT/n) for n in SOURCES},bank=bank,input=value,config=config)


def fresh(package,value,config,out,max_seconds=1800):
    package,out=Path(package).resolve(),Path(out).resolve();f=freeze(package,value,config)
    out.mkdir(parents=True,exist_ok=False);start=time.monotonic();save(out/'freeze.json',f)
    f['environment_entry_sha256']=sha(config['eda_env_script']);save(out/'freeze.json',f)
    result=dict(schema='ahb-fresh-control-cost-v1',freeze_sha256=sha(out/'freeze.json'),rows=[],compiles=[],all_controls_expected=False)
    bank=f['bank']
    def persist():result['wall_seconds']=time.monotonic()-start;save(out/'result.json',result)
    def unchanged():
        if freeze(package,value,config)!= {k:v for k,v in f.items() if k!='environment_entry_sha256'} or sha(config['eda_env_script'])!=f['environment_entry_sha256']:
            raise ValueError('Frozen source, contract or environment changed')
        if time.monotonic()-start>=max_seconds:raise TimeoutError('Frozen cost budget exhausted')
    persist()
    for row in bank['rows']:
        unchanged()
        if shutil.disk_usage(out).free<4*1024**3:raise RuntimeError('Free space below 4 GiB')
        d=out/('control-%02d'%row['index']);d.mkdir();work=d/'build';work.mkdir()
        (d/'candidate.sv').write_bytes((package/'controls'/(row['name']+'.sv')).read_bytes())
        (d/'tb.sv').write_text(fresh_checker(value,row['index']));(d/'vectors.txt').write_text(vector_text(value))
        binding={n:sha(d/n) for n in ('candidate.sv','tb.sv','vectors.txt')}
        def execute(label,args,limit):
            unchanged()
            if any(sha(d/n)!=h for n,h in binding.items()):raise ValueError('Executed material changed')
            limit=min(limit,max(1,int(max_seconds-(time.monotonic()-start))))
            command='source '+shlex.quote(config['eda_env_script'])+' || exit 125; ulimit -v 4194304; exec '
            command+=' '.join(shlex.quote(str(a)) for a in ['timeout','-k','10',str(limit)]+args)
            t=time.monotonic()
            with (d/(label+'.log')).open('wb') as log:
                try:p=subprocess.run(['/bin/bash','-lc',command],cwd=str(work),stdout=log,stderr=subprocess.STDOUT,timeout=limit+20);rc=p.returncode
                except subprocess.TimeoutExpired:rc=124
            return dict(exit_code=rc,wall_seconds=time.monotonic()-t,log_sha256=sha(d/(label+'.log')))
        args=['vcs','-full64','-sverilog','-ntb_opts','uvm','-timescale=1ns/1ps','+define+UVM_DISABLE_AUTO_ITEM_RECORDING','+define+UVM_PACKER_MAX_BYTES=1500000','+define+SVT_APB_MAX_DATA_WIDTH=32','+define+SVT_APB_MAX_ADDR_WIDTH=32','+define+SVT_APB_MAX_NUM_SLAVES_1']
        for role in ('ahb','apb'):
            for folder in ('include/sverilog','src/sverilog/vcs'):args.append('+incdir+'+str(Path(config[role])/folder))
        args += [str(d/'candidate.sv'),str(d/'tb.sv'),'-top','tb','-o','simv']
        comp=execute('compile',args,600)
        if comp['exit_code']!=0:
            result['compiles'].append(dict(index=row['index'],inputs=binding,execution=comp));persist();return result
        binary=sha(work/'simv');result['compiles'].append(dict(index=row['index'],inputs=binding,binary_sha256=binary,execution=comp));persist()
        for phase,pipeline in conditions(row):
            if sha(work/'simv')!=binary:raise ValueError('Compiled artifact changed')
            label='sim-reset-%d-pipeline-%d'%(phase,pipeline)
            execution=execute(label,[str(work/'simv'),'+UVM_VERBOSITY=UVM_LOW','+UVM_MAX_QUIT_COUNT=1','+vectors='+str(d/'vectors.txt'),'+reset_phase=%d'%phase,'+pipeline=%d'%pipeline],120)
            log=(d/(label+'.log')).read_text(errors='replace');verdict=simulation_result(log,execution['exit_code'],value,phase,pipeline)
            classified=classify(log,execution['exit_code'],bank,row['index'],phase,pipeline)
            record=dict(index=row['index'],name=row['name'],source_sha256=sha(d/'candidate.sv'),reset_phase=phase,pipeline=pipeline,label=label,execution=execution,verdict=verdict,control_outcome=classified)
            result['rows'].append(record);persist();print(json.dumps(dict(control=row['name'],phase=phase,pipeline=pipeline,expected=classified['expected'])),flush=True)
            if not classified['expected'] or verdict['reward']!=int(row['positive']):return result
        # Candidate-specific build is no longer executable work: keep hashes,
        # sources and all logs; release only this completed rebuildable tree.
        cleanup=time.monotonic();shutil.rmtree(str(work))
        result['compiles'][-1]['build_cleanup_seconds']=time.monotonic()-cleanup
        result['compiles'][-1]['build_removed_after_complete']=True;persist()
    unchanged();result['all_controls_expected']=True;persist();return result


def audit_fresh(package,value,config,out):
    package,out=Path(package),Path(out);f=read(out/'freeze.json');expected=freeze(package,value,config)
    if {k:v for k,v in f.items() if k!='environment_entry_sha256'}!=expected:raise ValueError('Fresh execution freeze differs')
    r=read(out/'result.json');bank=f['bank'];runs=[(row,a,b) for row in bank['rows'] for a,b in conditions(row)]
    if r.get('schema')!='ahb-fresh-control-cost-v1' or r.get('all_controls_expected') is not True or r['freeze_sha256']!=sha(out/'freeze.json') or len(r['compiles'])!=len(bank['rows']) or len(r['rows'])!=len(runs):
        raise ValueError('Incomplete fresh execution')
    for row,comp in zip(bank['rows'],r['compiles']):
        d=out/('control-%02d'%row['index'])
        if (comp['index']!=row['index'] or comp['execution']['exit_code']!=0 or comp['execution']['log_sha256']!=sha(d/'compile.log')
                or comp['inputs']!={n:sha(d/n) for n in ('candidate.sv','tb.sv','vectors.txt')}
                or sha(d/'candidate.sv')!=row['source_sha256'] or (d/'tb.sv').read_text()!=fresh_checker(value,row['index'])
                or (d/'vectors.txt').read_text()!=vector_text(value) or not re.fullmatch('[a-f0-9]{64}',comp.get('binary_sha256',''))):
            raise ValueError('Fresh compiled candidate/checker/input differs')
    rows=[];toolchain=None
    for actual,(row,phase,pipeline) in zip(r['rows'],runs):
        label='sim-reset-%d-pipeline-%d'%(phase,pipeline);log=out/('control-%02d'%row['index'])/(label+'.log')
        if ((actual['index'],actual['name'],actual['source_sha256'],actual['reset_phase'],actual['pipeline'],actual['label'])!=(row['index'],row['name'],row['source_sha256'],phase,pipeline,label)
                or sha(log)!=actual['execution']['log_sha256']):raise ValueError('Fresh scenario binding differs')
        text=log.read_text(errors='replace');identity=observed(text)
        if toolchain is not None and identity!=toolchain:raise ValueError('Toolchain changed')
        toolchain=identity;projected=simulation_result(text,actual['execution']['exit_code'],value,phase,pipeline)
        outcome=classify(text,actual['execution']['exit_code'],bank,row['index'],phase,pipeline)
        if projected!=actual['verdict'] or outcome!=actual['control_outcome'] or not outcome['expected'] or projected['reward']!=int(row['positive']):
            raise ValueError('Fresh result unsupported by log')
        rows.append(dict(name=row['name'],source_sha256=row['source_sha256'],reset_phase=phase,pipeline=pipeline,verdict=projected,log_sha256=sha(log)))
    return dict(rows=rows,observed_toolchain=toolchain,environment_entry_sha256=f['environment_entry_sha256'],
                compile_count=len(r['compiles']),simulation_count=len(r['rows']),compile_seconds=sum(c['execution']['wall_seconds'] for c in r['compiles']),
                simulation_seconds=sum(x['execution']['wall_seconds'] for x in r['rows']),wall_seconds=r['wall_seconds'])


def compare(package,value,config,shared,fresh_dir):
    s=shared_audit(package,shared);f=audit_fresh(package,value,config,fresh_dir)
    if read(Path(shared)/'bank/input.json')!=value or read(Path(shared)/'config.json')!=config or s['observed_toolchain']!=f['observed_toolchain'] or read(Path(shared)/'freeze.json')['environment_entry_sha256']!=f['environment_entry_sha256']:
        raise ValueError('Shared and fresh experimental inputs differ')
    comparable=lambda r:{k:v for k,v in r.items() if k!='log_sha256'}
    if [comparable(r) for r in s['rows']]!=[comparable(r) for r in f['rows']]:raise ValueError('Actual verdict or activity differs between builds')
    raw=read(Path(shared)/'controls/result.json')
    shared_cost=dict(compile_count=1,simulation_count=len(raw['rows']),compile_seconds=s['compile_seconds'],simulation_seconds=sum(x['wall_seconds'] for x in raw['rows']),wall_seconds=s['wall_seconds'])
    fresh_cost={k:f[k] for k in shared_cost}
    return dict(schema='ahb-matched-build-comparison-v1',task_id=s['task_id'],matched=True,admitted=False,
                package_manifest_sha256=s['package_manifest_sha256'],input_sha256=s['input_sha256'],toolchain=s['observed_toolchain'],
                controls=len(read(Path(shared)/'bank/bank.json')['rows']),scenario_pairs=len(s['rows']),
                fresh=fresh_cost,shared=shared_cost,
                wall_speedup=fresh_cost['wall_seconds']/shared_cost['wall_seconds'],
                rows=[comparable(r) for r in s['rows']],
                scope='One identical closed-control workload; no arbitrary-candidate cache, no inherited task admission.')


def run_plan(planfile,configfile,out):
    plan=read(planfile);config=read(configfile);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    if plan.get('schema')!='ahb-matched-cost-plan-v1' or plan.get('sources')!={n:sha(ROOT/n) for n in SOURCES}:raise ValueError('Frozen cost plan mismatch')
    if type(plan.get('max_seconds'))!=int or not 600<=plan['max_seconds']<=3600:raise ValueError('Bounded total execution time required')
    if len(plan['instances'])!=2 or [x['order'] for x in plan['instances']]!=[['shared','fresh'],['fresh','shared']]:raise ValueError('Two counterordered instances required')
    save(out/'plan.json',plan);save(out/'config.json',config);start=time.monotonic();results=[]
    for i,item in enumerate(plan['instances']):
        package=Path(item['package']);value=read(item['input']);d=out/('instance-%02d'%i);d.mkdir()
        if sha(package/'manifest.json')!=item['manifest_sha256'] or sha(item['input'])!=item['input_sha256']:raise ValueError('Frozen instance changed')
        for mode in item['order']:
            if time.monotonic()-start>plan['max_seconds']:raise TimeoutError('Batch bound exhausted')
            print(json.dumps(dict(instance=i,mode=mode,status='starting')),flush=True)
            if mode=='shared':
                if not shared_run(package,value,config,d/'shared'):raise RuntimeError('Unexpected shared control outcome')
            else:
                if not fresh(package,value,config,d/'fresh',max_seconds=min(1800,plan['max_seconds']-(time.monotonic()-start)))['all_controls_expected']:raise RuntimeError('Unexpected fresh control outcome')
        r=compare(package,value,config,d/'shared',d/'fresh');save(d/'comparison.json',r);results.append(r)
        save(out/'result.json',dict(schema='ahb-matched-cost-results-v1',complete=len(results)==2,comparisons=results,wall_seconds=time.monotonic()-start,model_calls=0))
    return results


if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='command');s.required=True
    a=s.add_parser('run');a.add_argument('plan');a.add_argument('config');a.add_argument('out')
    a=s.add_parser('audit')
    for n in ('package','input','config','shared','fresh'):a.add_argument(n)
    a=p.parse_args()
    if a.command=='run':run_plan(a.plan,a.config,a.out)
    else:print(json.dumps(compare(a.package,read(a.input),read(a.config),a.shared,a.fresh),indent=2))
