"""Build the qualified read responder and acquire its output-enable trace with a real host."""
from hashlib import sha256
from pathlib import Path
import json
import shlex
import subprocess
import time


def main():
    cfg = json.loads(Path('config.json').read_text())
    script = Path(cfg['eda_env_script'])
    if sha256(script.read_bytes()).hexdigest()!=cfg['environment_entry_sha256']:
        raise ValueError('Changed tool environment')
    base = cfg['swd_vip_setup_root']
    uvm = cfg['swd_uvm_root']+'/src'
    args = ['vcs','-full64','-sverilog','-timescale=1ns/1ps','+define+SVT_SWD','+define+SVT_UVM_TECHNOLOGY',
            '+define+SYNOPSYS_SV','+define+UVM_PACKER_MAX_BYTES=1500000','+define+UVM_DISABLE_AUTO_ITEM_RECORDING',
            '-CFLAGS','-DVCS','+incdir+'+uvm,uvm+'/dpi/uvm_dpi.cc']
    args += ['+incdir+'+base+'/'+d for d in ('src/sverilog/vcs','include/sverilog','src/verilog/vcs','include/verilog')]
    args += ['-y',base+'/src/verilog/vcs','+libext+.v','-top','top','-o','simv',
             str(Path('candidate.sv').resolve()),str(Path('tb.sv').resolve())]
    out = Path('grade')
    build = out/'build'
    build.mkdir(parents=True)
    (build/'commands.txt').write_bytes(Path('commands.txt').read_bytes())
    result = {}
    for step,cmd in [('compile',args),('simulation',['./simv','+ntb_random_seed=123','+UVM_VERBOSITY=UVM_LOW'])]:
        started = time.monotonic()
        proc = subprocess.run(['/bin/bash','-lc','source '+shlex.quote(str(script))+
                    ' || exit 125; ulimit -v 4194304; exec timeout -k 5 210 '+' '.join(map(shlex.quote,cmd))],
                    cwd=build,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=225)
        result[step+'_seconds'] = time.monotonic()-started
        result[step+'_exit'] = proc.returncode
        (out/(step+'.log')).write_bytes(proc.stdout)
        (out/'run.json').write_text(json.dumps(result))
        if proc.returncode:
            raise RuntimeError('Incomplete host capture')


if __name__=='__main__':
    main()
