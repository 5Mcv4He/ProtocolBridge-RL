"""Complete routed-conversion controls with real VIP and independent ledgers."""
import argparse,json,re,shlex,subprocess,tempfile,time
from pathlib import Path
from .generate import generate,SOURCES as MATERIAL_SOURCES,ROOT,sha,save
from .materials import ports,input_rows,vector_text
SOURCES=sorted(set(MATERIAL_SOURCES+['task_families/ahb_router_v1/campaign.py','task_families/router_v3/toolchain.py']))
read=lambda p:json.loads(Path(p).read_text())


def conditions(row,targets):
    if row['positive']:return [(0,0,0),(0,1,0)]+[(phase,0,target) for target in range(targets) for phase in (1,2,3)]
    return [(3,0,targets-1)] if row['fault']==7 else [(0,0,0)]


def materialize(package,out):
    p=Path(package);c=read(p/'contract.json');m=read(p/'manifest.json')
    with tempfile.TemporaryDirectory() as d:canonical=generate(c,Path(d)/'p')
    if m!=canonical or any(sha(p/n)!=h for n,h in m['files'].items()):raise ValueError('Canonical complete package required')
    out=Path(out);out.mkdir(parents=True,exist_ok=False);n=len(m['controls']);nt=m['targets'];text=ports(c)+' integer selected=-1;\n'
    for signal,width in [('hreadyout',''),('hresp',''),('hrdata','[31:0]'),('psel','[%d:0]'%(nt-1)),('penable',''),('pwrite',''),('paddr','[31:0]'),('pwdata','[31:0]'),('pstrb','[3:0]'),('pprot','[2:0]')]:
        text+=' wire %s %s_bank[%d];assign %s=%s_bank[selected];\n'%(width,signal,n,signal,signal)
    text+=' initial begin if(!$value$plusargs("control=%%d",selected)||selected<0||selected>=%d)$fatal(1,"PB_INFRA invalid control");$display("PB_CONTROL selected=%%0d",selected);end\n'%n
    ins=['clk','htrans','haddr','hwdata','hwrite','hsize','pready','pslverr','prdata'];outs=['hreadyout','hresp','hrdata','psel','penable','pwrite','paddr','pwdata','pstrb','pprot']
    for i,row in enumerate(m['controls']):
        conn=['.%s(%s)'%(x,x) for x in ins]+['.rst_n(rst_n && selected==%d)'%i,'.hsel(hsel && selected==%d)'%i]+['.%s(%s_bank[%d])'%(x,x,i) for x in outs]
        text+=' variant_%d dut_%d(%s);\n'%(i,i,','.join(conn))
    text+='endmodule\n'
    for i,row in enumerate(m['controls']):
        body=(p/'controls'/(row['name']+'.sv')).read_text().replace('module bridge(','module variant_%d('%i,1).replace('conversion_core','conversion_core_%d'%i)
        text+=body
    (out/'bank.sv').write_text(text);(out/'tb.sv').write_bytes((p/'tb.sv').read_bytes())
    return m


def classify(log,rc,c,rows,phase,pipeline,reset_target,control):
    if rc in (124,137) or 'PB_A2P_TIMEOUT' in log:return dict(reward=None,category='test_incomplete')
    if re.findall(r'^PB_CONTROL selected=(\d+)$',log,re.M)!=[str(control)]:return dict(reward=None,category='infrastructure_error')
    if re.search(r'(?:UVM_(?:FATAL|ERROR).*\[PB_INFRA\])|FATAL.*PB_INFRA',log):return dict(reward=None,category='infrastructure_error')
    # Only explicit independent functional or pin timing failures prove a negative.
    failures=re.findall(r'UVM_(?:ERROR|FATAL)[^\n]*\[(PB_FUNCTION|PB_TIMING)\]([^\n]*)',log)
    if failures:return dict(reward=0,category='transaction_functional_error' if failures[0][0]=='PB_FUNCTION' else 'protocol_timing_error',diagnostic=failures[0][1].strip()[:300])
    if rc or not re.search(r'UVM_ERROR\s*:\s*0\b',log) or not re.search(r'UVM_FATAL\s*:\s*0\b',log):return dict(reward=None,category='unclassified_verification_failure')
    n=len(rows);start=int(phase==3);active=rows[start:];targets=len(c['windows'])
    expected=(n-start,n-start,sum(x['apb'] for x in active),sum(x['apb'] for x in active),sum(x['error'] for x in active),sum(x['wait'] for x in active if x['apb']))
    found=re.findall(r'^PB_A2P_DONE accepted=(\d+) completed=(\d+) apb=(\d+) monitor=(\d+) errors=(\d+) waits=(\d+)$',log,re.M)
    if len(found)!=1 or tuple(map(int,found[0]))!=expected:return dict(reward=None,category='incomplete_activity')
    found=re.findall(r'^PB_ROUTE_TARGET target=(\d+) completed=(\d+) monitor=(\d+) waits=([0-9a-fA-F]+) contrast=(\d+)$',log,re.M)
    if len(found)!=targets:return dict(reward=None,category='incomplete_target_activity')
    for i,(slot,done,monitor,waits,contrast) in enumerate(found):
        count=sum(x['target']==i for x in active)
        if (int(slot),int(done),int(monitor),int(waits,16))!=(i,count,count,255) or int(contrast)<2:return dict(reward=None,category='incomplete_target_activity')
    if re.findall(r'^PB_ROUTE_DONE targets=(\d+) reset_target=(\d+)$',log,re.M)!=[(str(targets),str(reset_target))]:return dict(reward=None,category='incomplete_target_identity')
    reset=re.findall(r'^PB_A2P_RESET cancelled=(\d+) stage=(\d+)$',log,re.M)
    if reset!=([('1',str(phase))] if phase else []):return dict(reward=None,category='incomplete_reset_activity')
    commit=re.findall(r'^PB_A2P_COMMIT_RESET external=(\d+) retired=(\d+) preserved_reads=(\d+)$',log,re.M)
    if commit!=([('1','0','1')] if phase==3 else []):return dict(reward=None,category='incomplete_commit_activity')
    overlap=re.findall(r'^PB_A2P_OVERLAP observed=(\d+) requested=(\d+)$',log,re.M)
    if len(overlap)!=1 or int(overlap[0][1])!=pipeline or pipeline and int(overlap[0][0])==0:return dict(reward=None,category='incomplete_overlap_activity')
    switches=re.findall(r'^PB_ROUTE_SWITCH observed=(\d+)$',log,re.M)
    if len(switches)!=1 or int(switches[0])>int(overlap[0][0]) or pipeline and not int(switches[0]):
        return dict(reward=None,category='incomplete_switch_activity')
    return dict(reward=1,category='pass',switches=int(switches[0]),activity=dict(zip(('accepted','completed','apb','monitor','errors','wait_edges'),expected)),targets=targets,reset_target=reset_target,reset_phase=phase,pipeline=pipeline)


def run(package,config,out,max_seconds=1800,only_positive=False):
    package=Path(package).resolve();out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False);m=materialize(package,out/'bank');c=read(package/'contract.json');work=out/'build';work.mkdir();started=time.monotonic()
    if set(config)!={'eda_env_script','ahb','apb'} or type(max_seconds)!=int or not 300<=max_seconds<=3600:raise ValueError('Bounded trusted configuration required')
    freeze=dict(sources={n:sha(ROOT/n) for n in SOURCES},package_manifest_sha256=sha(package/'manifest.json'),files={n:sha(out/'bank'/n) for n in ('bank.sv','tb.sv')},environment_entry_sha256=sha(config['eda_env_script']),only_positive=only_positive)
    save(out/'freeze.json',freeze);save(out/'config.json',config);r=dict(schema='ahb-router-controls-v1',complete=False,admitted=False,rows=[],only_positive=only_positive)
    def persist():r['wall_seconds']=time.monotonic()-started;save(out/'result.json',r)
    def execute(label,args,limit):
        if freeze['sources']!={n:sha(ROOT/n) for n in SOURCES} or sha(config['eda_env_script'])!=freeze['environment_entry_sha256']:raise ValueError('Frozen source changed')
        if sha(package/'manifest.json')!=freeze['package_manifest_sha256'] or any(sha(package/k)!=v for k,v in m['files'].items()):
            raise ValueError('Package changed')
        if any(sha(out/'bank'/k)!=v for k,v in freeze['files'].items()) or ('binary_sha256' in r and sha(work/'simv')!=r['binary_sha256']):
            raise ValueError('Build changed')
        if time.monotonic()-started>=max_seconds:raise TimeoutError('Declared campaign budget exhausted')
        limit=min(limit,max(1,int(max_seconds-(time.monotonic()-started))))
        command='source '+shlex.quote(config['eda_env_script'])+' || exit 125; ulimit -v 4194304; exec '+' '.join(shlex.quote(str(x)) for x in ['timeout','-k','10',limit]+args)
        t=time.monotonic()
        with (out/(label+'.log')).open('wb') as log:
            try:result=subprocess.run(['/bin/bash','-lc',command],cwd=str(work),stdout=log,stderr=subprocess.STDOUT,timeout=limit+20);rc=result.returncode
            except subprocess.TimeoutExpired:rc=124
        return dict(exit_code=rc,wall_seconds=time.monotonic()-t,log_sha256=sha(out/(label+'.log')))
    args=['vcs','-full64','-sverilog','-ntb_opts','uvm','-timescale=1ns/1ps','+define+UVM_DISABLE_AUTO_ITEM_RECORDING','+define+UVM_PACKER_MAX_BYTES=1500000','+define+SVT_APB_MAX_DATA_WIDTH=32','+define+SVT_APB_MAX_ADDR_WIDTH=32','+define+SVT_APB_MAX_NUM_SLAVES_1']
    for role in ('ahb','apb'):
        for folder in ('include/sverilog','src/sverilog/vcs'):args.append('+incdir+'+str(Path(config[role])/folder))
    args +=[str(out/'bank/bank.sv'),str(out/'bank/tb.sv'),'-top','tb','-o','simv']
    persist();r['compile']=execute('compile',args,600);persist()
    if r['compile']['exit_code']:return r
    r['binary_sha256']=sha(work/'simv');persist()
    for i,row in enumerate(m['controls']):
        if only_positive and not row['positive']:continue
        for phase,pipeline,target in conditions(row,m['targets']):
            label='control-%d-reset-%d-pipeline-%d-target-%d'%(i,phase,pipeline,target)
            e=execute(label,[str(work/'simv'),'+UVM_VERBOSITY=UVM_LOW','+UVM_MAX_QUIT_COUNT=1','+vectors='+str(package/'inputs'/('target-%d.txt'%target)),'+control=%d'%i,'+reset_phase=%d'%phase,'+pipeline=%d'%pipeline,'+reset_target=%d'%target],120)
            log=(out/(label+'.log')).read_text(errors='replace');v=classify(log,e['exit_code'],c,read(package/'inputs'/('target-%d.json'%target)),phase,pipeline,target,i)
            r['rows'].append(dict(index=i,name=row['name'],positive=row['positive'],source_sha256=row['source_sha256'],reset_phase=phase,pipeline=pipeline,reset_target=target,label=label,execution=e,verdict=v));persist()
            print(json.dumps(dict(control=row['name'],phase=phase,target=target,verdict=v)),flush=True)
            if v['reward']!=int(row['positive']):return r
    if not only_positive:
        # Pair a rotated oracle with a DUT that makes exactly that routing mistake.
        rows=input_rows(c)
        for row in rows:
            if row['apb']:row['target']=(row['target']+1)%m['targets']
        challenge=out/'rotated.txt'
        challenge.write_text(vector_text(rows))
        index=next(i for i,x in enumerate(m['controls']) if x['fault']==1)
        r['challenges']=[]
        for label,selector,path,expected in [
                ('common_error',index,challenge,'Routing oracle disagrees with independent aperture anchor'),
                ('invalid_selector',len(m['controls']),package/'inputs/target-0.txt','PB_INFRA invalid control')]:
            e=execute(label,[str(work/'simv'),'+UVM_MAX_QUIT_COUNT=1','+vectors='+str(path),'+control=%d'%selector],120)
            log=(out/(label+'.log')).read_text(errors='replace')
            ok=expected in log and 'PB_A2P_DONE' not in log and e['exit_code'] not in (124,137) and 'PB_INFRA' in log
            r['challenges'].append(dict(label=label,execution=e,rejected=ok));persist()
            if not ok:return r
    r['complete']=True;persist();return r


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('package');p.add_argument('config');p.add_argument('out');p.add_argument('--max-seconds',type=int,default=1800);p.add_argument('--only-positive',action='store_true');a=p.parse_args();r=run(a.package,read(a.config),a.out,a.max_seconds,a.only_positive);raise SystemExit(0 if r['complete'] else 2)
