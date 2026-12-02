"""Experimental finite-conversion controls. This is not full task admission."""
import argparse
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import time
from pathlib import Path
from .control_bank import sha


def classify(log,rc,m,index,reset_phase=0,pipeline=0):
    unknown=dict(status='ENV_ERROR',expected=False)
    if rc or 'PB_INFRA' in log or 'PB_A2P_TIMEOUT' in log:return unknown
    if re.findall(r'^PB_CONTROL selected=(\d+)$',log,re.M)!=[str(index)]:return unknown
    errors=re.findall(r'^UVM_ERROR\s*:\s*(\d+)\s*$',log,re.M)
    fatals=re.findall(r'^UVM_FATAL\s*:\s*(\d+)\s*$',log,re.M)
    if len(errors)!=1 or fatals!=['0']:return unknown
    known=re.findall(r'^UVM_ERROR[^\n]*\[(PB_FUNCTION|PB_TIMING|register_fail:AMBA:[^\]]+)\]',log,re.M)
    row=m['rows'][index]
    if int(errors[0]):
        if len(known)!=int(errors[0]):return unknown
        fault=row['fault']
        appropriate=(fault in (1,2,5) and known==['PB_FUNCTION'] or
                     fault in (3,4,10) and all(x in ('PB_FUNCTION','PB_TIMING') or x.startswith('register_fail:AMBA:') for x in known) or
                     fault==6 and known==['register_fail:AMBA:APB2:signal_valid_pwdata_check'] or
                     fault in (7,11) and known==['PB_TIMING'] or
                     fault in (8,9) and known[0] in ('PB_TIMING','PB_FUNCTION'))
        return dict(status='RTL_FAIL',category=known[0],expected=not row['positive'] and appropriate)
    response_identity=re.findall(r'^PB_A2P_RESPONSE_IDENTITY addresses=(\d+)$',log,re.M)
    if len(response_identity)!=1 or int(response_identity[0])<2:return dict(status='INCOMPLETE_RESPONSE_IDENTITY',expected=False)
    overlap=re.findall(r'^PB_A2P_OVERLAP observed=(\d+) requested=(\d+)$',log,re.M)
    if len(overlap)!=1 or int(overlap[0][1])!=pipeline or (pipeline and int(overlap[0][0])==0):return dict(status='INCOMPLETE_PHASE_OVERLAP',expected=False)
    reset_markers=re.findall(r'^PB_A2P_RESET cancelled=(\d+) stage=(\d+)$',log,re.M)
    if reset_markers!=([('1',str(reset_phase))] if reset_phase else []):return dict(status='INCOMPLETE_RESET',expected=False)
    commit=re.findall(r'^PB_A2P_COMMIT_RESET external=(\d+) retired=(\d+) preserved_reads=(\d+)$',log,re.M)
    if commit!=([('1','0','1')] if reset_phase==3 else []):return dict(status='INCOMPLETE_COMMITTED_RESET',expected=False)
    done=re.findall(r'^PB_A2P_DONE accepted=(\d+) completed=(\d+) apb=(\d+) monitor=(\d+) errors=(\d+) waits=(\d+)$',log,re.M)
    skip=int(reset_phase==3)
    counts=(m['requests']-skip,m['requests']-skip,m['apb_transfers']-skip,m['apb_transfers']-skip,m['errors'],m['wait_edges'])
    if len(done)!=1 or tuple(map(int,done[0]))!=counts:return dict(status='INCOMPLETE',expected=False)
    return dict(status='PASS',expected=row['positive'],phase_overlaps=int(overlap[0][0]),response_contrast_addresses=int(response_identity[0]),activity=dict(zip(['accepted','completed','apb','monitor','errors','wait_edges'],counts)))


def run(package,config,out):
    package=Path(package).resolve();out=Path(out).resolve();m=json.loads((package/'bank.json').read_text())
    if set(config)!={'eda_env_script','ahb','apb'}:raise ValueError('Exact local deployment fields required')
    for key in config:Path(config[key]).resolve(strict=True)
    if any(sha(package/p)!=h for p,h in m['files'].items()):raise ValueError('Source mismatch')
    if shutil.disk_usage(out.parent).free<4*1024**3:raise RuntimeError('Free space below 4 GiB')
    out.mkdir(exist_ok=False);build=out/'build';build.mkdir();start=time.monotonic()
    result=dict(schema='ahb-conversion-controls-v5',manifest_sha256=sha(package/'bank.json'),runner_sha256=sha(__file__),rows=[],admitted=False)
    def save():
        result['wall_seconds']=time.monotonic()-start
        tmp=out/'result.tmp';tmp.write_text(json.dumps(result,indent=2)+'\n');tmp.replace(out/'result.json')
    def execute(label,argv,limit):
        command='source '+shlex.quote(config['eda_env_script'])+' || exit 125; ulimit -v 4194304; exec '
        command+=' '.join(shlex.quote(a) for a in ['timeout','-k','10',str(limit)]+argv)
        t=time.monotonic()
        with (out/(label+'.log')).open('wb') as log:
            try:p=subprocess.run(['/bin/bash','-lc',command],cwd=str(build),stdout=log,stderr=subprocess.STDOUT,timeout=limit+20);rc=p.returncode
            except subprocess.TimeoutExpired:rc=124
        return rc,time.monotonic()-t,(out/(label+'.log')).read_text(errors='replace')
    args=['vcs','-full64','-sverilog','-ntb_opts','uvm','-timescale=1ns/1ps','+define+UVM_DISABLE_AUTO_ITEM_RECORDING','+define+UVM_PACKER_MAX_BYTES=1500000','+define+SVT_APB_MAX_DATA_WIDTH=32','+define+SVT_APB_MAX_ADDR_WIDTH=32','+define+SVT_APB_MAX_NUM_SLAVES_1']
    for role in ('ahb','apb'):
        for folder in ('include/sverilog','src/sverilog/vcs'):args+=['+incdir+'+str(Path(config[role])/folder)]
    args +=[str(package/'bank.sv'),str(package/'tb.sv'),'-top','tb','-o','simv']
    save();rc,wall,log=execute('compile',args,600);result['compile']=dict(exit_code=rc,wall_seconds=wall);save()
    if rc:return result
    result['binary_sha256']=sha(build/'simv')
    runs=[(row,phase,pipeline) for row in m['rows'] for phase,pipeline in (((0,0),(1,0),(2,0),(3,0),(0,1)) if row['positive'] else (((3,0),) if row['fault']==11 else (((2,0),) if row['fault']==7 else (((0,1),) if row['fault']==8 else ((0,0),)))))]
    for row,phase,pipeline in runs:
        if any(sha(package/p)!=h for p,h in m['files'].items()) or sha(build/'simv')!=result['binary_sha256']:raise ValueError('Source or binary changed')
        i=row['index'];label='control-%d-reset-%d-pipeline-%d'%(i,phase,pipeline);rc,wall,log=execute(label,[str(build/'simv'),'+UVM_VERBOSITY=UVM_LOW','+UVM_MAX_QUIT_COUNT=1','+vectors='+str(package/'vectors.txt'),'+control=%d'%i,'+reset_phase=%d'%phase,'+pipeline=%d'%pipeline],120)
        outcome=classify(log,rc,m,i,phase,pipeline)
        result['rows'].append(dict(index=i,reset_phase=phase,pipeline=pipeline,label=label,name=row['name'],source_sha256=row['source_sha256'],exit_code=rc,wall_seconds=wall,log_sha256=sha(out/(label+'.log')),outcome=outcome));save()
        print(json.dumps(result['rows'][-1]),flush=True)
        if not outcome['expected']:break
    result['all_controls_expected']=len(result['rows'])==len(runs) and all(r['outcome']['expected'] for r in result['rows']);save()
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--package',required=True);p.add_argument('--config',required=True);p.add_argument('--out',required=True);a=p.parse_args()
    return 0 if run(a.package,json.loads(Path(a.config).read_text()),a.out).get('all_controls_expected') else 2
if __name__=='__main__':raise SystemExit(main())
