"""Independently compile one routed submission and execute all required stages."""
import argparse
import json
import re
import shlex
import shutil
import subprocess
import time
from pathlib import Path

from task_families.ahb_to_apb_v1.grade_results import compile_result, simulation_result
from .campaign import SOURCES as CONTROL_FILES, ROOT, conditions, read, sha
from .checker import render
from .materials import vector_text
from .policy import source_policy
from .roles import one

SOURCES=sorted(set(CONTROL_FILES+[
    'task_families/ahb_router_v1/'+f for f in ('roles.py','policy.py','grade.py')]+[
    'task_families/ahb_to_apb_v1/'+f for f in ('grade_inputs.py','grade_results.py')]+[
    'verification_components/rtl_interface_v1/ports.py']))


def classify(log,rc,rows,phase,pipe,target,nt):
    # Preserve original AHB pin, watchdog, reset and completion classifications.
    base = dict(vectors=[dict(x,wait_cycles=x['wait']) for x in rows])
    v = simulation_result(log,rc,base,phase,pipe)
    if v['reward']!=1:
        return v
    missing = dict(category='incomplete_verification',reward=None,verification_complete=False)
    if re.findall(r'^PB_ROUTE_DONE targets=(\d+) reset_target=(\d+)$',log,re.M)!=[(str(nt),str(target))]:
        return missing
    switches=re.findall(r'^PB_ROUTE_SWITCH observed=(\d+)$',log,re.M)
    if len(switches)!=1 or not pipe<=int(switches[0])<=v['phase_overlaps']:
        return missing
    matches=re.findall(r'^PB_ROUTE_TARGET target=(\d+) completed=(\d+) monitor=(\d+) waits=ff contrast=(\d+)$',log,re.M)
    if len(matches)!=nt:
        return missing
    counts=[]
    for i,(slot,n,mon,contrast) in enumerate(matches):
        count=sum(x['target']==i for x in rows[int(phase==3):])
        if not count or (int(slot),int(n),int(mon))!=(i,count,count) or int(contrast)<2:
            return missing
        counts.append(count)
    return dict(v,target_completions=counts,switches=int(switches[0]))


def scenario_list(c):
    return conditions({'positive':True},len(c['windows']))


def materials(c,value):
    expected=one(c,value['role'],value['seed'])
    if json.dumps(expected,sort_keys=True)!=json.dumps(value,sort_keys=True):
        raise ValueError('Role input mismatch')
    result={'tb.sv':render(c,len(value['suites'][0]))}
    for t,rows in enumerate(value['suites']):
        result['target-%d.txt'%t]=vector_text(rows)
    return result


def grade(out):
    out=Path(out).resolve()
    out.mkdir(exist_ok=False)
    c=read('contract.json')
    value=read('input.json')
    config=read('config.json')
    if set(config)!={'eda_env_script','ahb','apb'} or shutil.disk_usage(str(out)).free<4*1024**3:
        raise RuntimeError('Missing tool resources')
    reason=source_policy(Path('candidate.sv').read_text(),c)
    if reason:
        raise ValueError('Source preflight mismatch')
    for name,text in materials(c,value).items():
        (out/name).write_text(text)
    work=out/'build'
    work.mkdir()
    frozen=[Path(f).resolve() for f in ('candidate.sv','input.json','contract.json','config.json')]
    frozen+=[out/k for k in materials(c,value)]
    inputs={f.name:sha(f) for f in frozen}
    sources={n:sha(ROOT/n) for n in SOURCES}
    entry=sha(config['eda_env_script'])
    start=time.monotonic()
    r=dict(schema='routed-grade-v1',source_sha256=inputs['candidate.sv'],evaluation_role=value['role'],
           task_id=c['task_id'],inputs=inputs,sources=sources,environment_entry_sha256=entry,
           reward=None,category='infrastructure_error',verification_complete=False,runs=[])

    def save():
        r['wall_seconds']=time.monotonic()-start
        tmp=out/'result.tmp'
        tmp.write_text(json.dumps(r,indent=2)+'\n')
        tmp.replace(out/'result.json')

    def verify():
        if any(sha(f)!=inputs[f.name] for f in frozen) or sha(config['eda_env_script'])!=entry:
            raise ValueError('Grading inputs changed')
        if any(sha(ROOT/n)!=v for n,v in sources.items()):
            raise ValueError('Grading sources changed')
        if 'binary_sha256' in r and sha(work/'simv')!=r['binary_sha256']:
            raise ValueError('Simulation build changed')

    def execute(label,args,seconds):
        verify()
        cmd='source '+shlex.quote(config['eda_env_script'])+' || exit 125; ulimit -v 4194304; ulimit -f 131072; exec '
        cmd+=' '.join(shlex.quote(str(a)) for a in ['timeout','-k',10,seconds]+args)
        tick=time.monotonic()
        path=out/(label+'.log')
        with path.open('wb') as stream:
            try:
                rc=subprocess.run(['/bin/bash','-lc',cmd],cwd=str(work),stdout=stream,
                                  stderr=subprocess.STDOUT,timeout=seconds+20).returncode
            except subprocess.TimeoutExpired:
                rc=124
        verify()
        return dict(exit_code=rc,wall_seconds=time.monotonic()-tick,log_sha256=sha(path)),path.read_text(errors='replace')

    args=['vcs','-full64','-sverilog','-ntb_opts','uvm','-timescale=1ns/1ps',
          '+define+UVM_DISABLE_AUTO_ITEM_RECORDING','+define+UVM_PACKER_MAX_BYTES=1500000',
          '+define+SVT_APB_MAX_DATA_WIDTH=32','+define+SVT_APB_MAX_ADDR_WIDTH=32','+define+SVT_APB_MAX_NUM_SLAVES_1']
    for role in ('ahb','apb'):
        for folder in ('include/sverilog','src/sverilog/vcs'):
            args.append('+incdir+'+str(Path(config[role])/folder))
    save()
    comp,log=execute('compile',args+[Path('candidate.sv').resolve(),out/'tb.sv','-top','tb','-o','simv'],600)
    r['compile']=comp
    if comp['exit_code']:
        r.update(compile_result(log,comp['exit_code']))
        save()
        return r
    r['binary_sha256']=sha(work/'simv')
    save()
    for phase,pipe,t in scenario_list(c):
        label='sim-%d-%d-%d'%(phase,pipe,t)
        run,log=execute(label,[work/'simv','+UVM_VERBOSITY=UVM_LOW','+UVM_MAX_QUIT_COUNT=1',
                               '+vectors='+str(out/('target-%d.txt'%t)),'+reset_phase=%d'%phase,
                               '+pipeline=%d'%pipe,'+reset_target=%d'%t],120)
        v=classify(log,run['exit_code'],value['suites'][t],phase,pipe,t,len(c['windows']))
        r['runs'].append(dict(label=label,execution=run,verdict=v))
        save()
        if v['reward']!=1:
            break
    r.update({k:v[k] for k in ('reward','category','verification_complete')})
    save()
    return r


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('out')
    result=grade(parser.parse_args().out)
    raise SystemExit(0 if result['reward'] is not None else 2)
