"""Trusted fixed VCS invocation. Qualification only. No solver input."""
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
    # A fresh simulator process for every (challenge, objective).
    slots=config['slots']
    if not 2<=len(slots)<=8 or any(type(s)!=int or not 0<=s<8 for s in slots):
        raise ValueError('Unknown challenge schedule')
    steps=[('compile',['vcs','-full64','-sverilog','-timescale=1ns/1ps',
                      str(Path('bank.sv').resolve()),'-top','tb','-o','simv'])]
    steps.extend(('sim%d'%i,['./simv','+slot%d'%slot]) for i,slot in enumerate(slots))
    for step,args in steps:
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
