"""Bind a passive wire sampler into an installed SPMI extended-register exercise."""
from hashlib import sha256
import json
from pathlib import Path
import shlex
import subprocess
import time


def execute():
    cfg = json.loads(Path('config.json').read_text())
    entry = Path(cfg['eda_env_script'])
    if sha256(entry.read_bytes()).hexdigest() != cfg['environment_entry_sha256']:
        raise RuntimeError('Changed environment')
    source = Path(cfg['vip_root'])
    uvm = Path(cfg['uvm_root'])/'src'
    example = source/'examples/sverilog/mipi_spmi_svt/tb_mipi_spmi_svt_uvm_basic_sys'
    roots = [source/path for path in ('src/sverilog/vcs', 'include/sverilog', 'src/verilog/vcs', 'include/verilog')]
    roots.extend([uvm, example, example/'env', example/'hdl_interconnect', example/'tests'])
    args = ['vcs', '-full64', '-sverilog', '-timescale=1ns/1ps', '-CFLAGS', '-DVCS',
            '+define+SVT_UVM_TECHNOLOGY', '+define+SYNOPSYS_SV', '+define+UVM_DISABLE_AUTO_ITEM_RECORDING',
            '+define+UVM_PACKER_MAX_BYTES=1500000']
    args.extend('+incdir+'+str(r) for r in roots)
    args.extend([str(uvm/'dpi/uvm_dpi.cc'), str(example/'top.sv'), str(Path('pins.sv').resolve()),
                 '-top', 'test_top', '-o', 'simv'])
    build = Path('grade/build')
    build.mkdir(parents=True)
    report = {}
    for name, argv in [('compile', args), ('simulation', ['./simv', '+ntb_random_seed='+str(cfg['seed']),
                          '+UVM_TESTNAME=spmi_extended_register_write_read_test'])]:
        cmd = ('source '+shlex.quote(str(entry))+' || exit 125; ulimit -v 4194304; '
               'ulimit -f 131072; exec timeout -k 5 160 '+' '.join(map(shlex.quote, argv)))
        start = time.monotonic()
        p = subprocess.run(['/bin/bash', '-lc', cmd], cwd=str(build), stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=180)
        report[name+'_seconds'] = time.monotonic()-start
        report[name+'_exit'] = p.returncode
        (build.parent/(name+'.log')).write_bytes(p.stdout)
        (build.parent/'run.json').write_text(json.dumps(report))
        if p.returncode:
            raise RuntimeError('Failed capture')
    for f in build.glob('*.transaction_trace'):
        (build.parent/f.name).write_bytes(f.read_bytes())


if __name__ == '__main__':
    execute()
