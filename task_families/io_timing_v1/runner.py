"""Trusted remote execution. The solver cannot supply Tcl or select the library."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import time


def digest(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()


def main():
    conf = json.loads(Path('job-config.json').read_text())
    env = conf['environment']
    if digest(env)!=conf['setup']:
        raise RuntimeError('Changed environment')
    # Use a fixed command and a positional parameter for the trusted environment.
    result = subprocess.check_output(['bash','-c','source "$1" >/dev/null && env -0','bash',env])
    tools = dict(item.decode().split('=',1) for item in result.split(b'\0') if item)
    lib = tools['CLASS_DB']
    if digest(lib)!=conf['library']:
        raise RuntimeError('Changed library')
    root = Path('grade')
    root.mkdir()
    stats = {}
    for name,tool,args in [('dc','dc_shell',['-64bit','-f','dc.tcl']),('pt','pt_shell',['-f','measure.tcl'])]:
        start = time.monotonic()
        with (root/(name+'.log')).open('xb') as log:
            r = subprocess.run(['timeout','-k','5','120',tool]+args,env=tools,stdout=log,stderr=subprocess.STDOUT)
        stats[name] = dict(exit=r.returncode,seconds=time.monotonic()-start)
        if r.returncode or not Path('mapped.v').exists():
            break
        if name=='dc':
            stats['mapped'] = digest('mapped.v')
    if digest(lib)!=conf['library'] or digest(env)!=conf['setup']:
        raise RuntimeError('Environment drift')
    if Path('mapped.v').is_file():
        (root/'mapped.v').write_bytes(Path('mapped.v').read_bytes())
    (root/'timing.json').write_text(json.dumps(stats))


if __name__=='__main__':
    main()
