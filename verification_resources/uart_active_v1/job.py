"""Trusted fixed VCS invocation. The only submitted data are bounded integers."""
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time


def execute():
    config = json.loads(Path('config.json').read_text())
    entry = Path(config['eda_env_script'])
    if hashlib.sha256(entry.read_bytes()).hexdigest() != config['environment_entry_sha256']:
        raise RuntimeError('Environment changed')
    out = Path('grade').resolve()
    build = out/'build'
    build.mkdir(parents=True)
    report = {}
    data = json.loads(Path('candidate.json').read_text())
    (build/'input.hex').write_text(''.join('%02x\n'%x for x in data+[0]*(8-len(data))))
    base=config['uart_vip_setup_root']
    uvm=config['uart_uvm_root']+'/src'
    flags=['vcs','-full64','-sverilog','-timescale=1ns/1ps','-CFLAGS','-DVCS',
           '+define+SVT_UART','+define+SVT_UVM_TECHNOLOGY','+define+SYNOPSYS_SV','+define+UVM_PACKER_MAX_BYTES=8000']
    flags+=['+incdir+'+base+'/'+d for d in ('src/sverilog/vcs','include/sverilog','src/verilog/vcs','include/verilog')]
    flags+=['+incdir+'+uvm,uvm+'/dpi/uvm_dpi.cc',str(Path(__file__).resolve().with_name('tb.sv')),'-top','tb','-o','simv']
    for step,args in [('compile',flags),('simulation',['./simv','+UVM_VERBOSITY=UVM_LOW',
                          '+count='+str(len(data)), '+gap='+str(config['gap'])])]:
        cmd = ('source '+shlex.quote(str(entry))+' || exit 125; ulimit -v 4194304; '
               'ulimit -f 131072; exec timeout -k 5 120 '+' '.join(map(shlex.quote,args)))
        start = time.monotonic()
        p = subprocess.run(['/bin/bash','-lc',cmd],cwd=str(build),stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT,timeout=140)
        report[step+'_seconds'] = time.monotonic()-start
        report[step+'_exit'] = p.returncode
        (out/(step+'.log')).write_bytes(p.stdout)
        (out/'run.json').write_text(json.dumps(report))
        if p.returncode:
            raise RuntimeError('Control bank failed')


if __name__ == '__main__':
    execute()
