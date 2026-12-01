import json,hashlib,subprocess,time,shlex,shutil
from pathlib import Path
from task_families.apb_register_v1.results import compile_result,simulation_result
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
m=json.loads(Path('manifest.json').read_text());cfg=json.loads(Path('config.json').read_text())
assert all(sha(p)==h for p,h in m['files'].items())
assert shutil.disk_usage('.').free>4*1024**3
root=Path.cwd();build=root/'build';build.mkdir();start=time.monotonic();results=[]
def execute(argv,name,limit):
 t=time.monotonic();cmd='source '+shlex.quote(cfg['eda_env_script'])+' || exit 125; ulimit -v 4194304; exec '+shlex.join(['timeout','-k','5',str(limit)]+argv) if hasattr(shlex,'join') else 'source '+shlex.quote(cfg['eda_env_script'])+' || exit 125; ulimit -v 4194304; exec '+' '.join(shlex.quote(x) for x in ['timeout','-k','5',str(limit)]+argv)
 p=subprocess.run(['/bin/bash','-lc',cmd],cwd=str(build),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=limit+15)
 log=p.stdout.decode(errors='replace');Path(name+'.log').write_text(log);return log,p.returncode,time.monotonic()-t
vip=Path(cfg['vip_root'])/'apb'
argv=['vcs','-full64','-sverilog','-ntb_opts','uvm','-timescale=1ns/1ps','+define+SVT_APB_MAX_DATA_WIDTH=32','+define+SVT_APB_MAX_ADDR_WIDTH=32','+define+SVT_APB_MAX_NUM_SLAVES_1','+define+UVM_DISABLE_AUTO_ITEM_RECORDING','+incdir+'+str(vip/'include/sverilog'),'+incdir+'+str(vip/'src/sverilog/vcs'),'+incdir+'+str(root),str(root/'candidate.sv'),str(root/'tb.sv'),'-top','tb','-o','simv']
log,rc,wall=execute(argv,'compile',600)
r=dict(schema='register-shared-build-probe-v1',compile_exit=rc,compile_wall_seconds=wall,rows=results,admitted=False)
Path('result.json').write_text(json.dumps(r,indent=2))
if rc:raise SystemExit(1)
r['binary_sha256']=sha(build/'simv')
for row in m['rows']:
 assert time.monotonic()-start<1500
 assert all(sha(p)==h for p,h in m['files'].items()) and sha(build/'simv')==r['binary_sha256']
 i=row['index'];log,rc,wall=execute([str(build/'simv'),'+UVM_VERBOSITY=UVM_NONE','+UVM_MAX_QUIT_COUNT=1','+bank='+str(i),'+vectors='+str(root/('vectors-%d.txt'%i))],'simulation-%d'%i,120)
 c=row['contract'];outcome=simulation_result(log,rc,row['transfers'],row['resets'],row['transfers']*c['wait_cycles'],len(c['registers']))
 ok=outcome['reward']==1 if row['positive'] else outcome['reward']==0 and outcome['category'] in ('transaction_functional_error','protocol_timing_error')
 results.append(dict(index=i,source_sha256=row['source_sha256'],task_id=row['task_id'],positive=row['positive'],outcome=outcome,simulation_exit=rc,wall_seconds=wall,accepted=ok))
 r['wall_seconds']=time.monotonic()-start;Path('result.json').write_text(json.dumps(r,indent=2));print(json.dumps(results[-1]),flush=True)
 if not ok:raise SystemExit(2)
