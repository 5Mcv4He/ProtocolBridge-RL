"""Serial, guarded measured probes; stop increasing pressure after any failed cell."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--storage',type=Path,required=True)
    p.add_argument('--size',choices=['05','15','3'],required=True)
    p.add_argument('--lengths',type=int,nargs='+',default=[512,1024,2048,4096])
    p.add_argument('--layers',type=int,default=4)
    p.add_argument('--rank',type=int,default=8)
    p.add_argument('--target',type=int,default=128)
    p.add_argument('--precision',choices=['q4','bf16'],default='q4')
    a=p.parse_args()
    for length in a.lengths:
        name=f'probe{a.size}-{a.precision}-{length}-L{a.layers}-R{a.rank}'
        if a.target!=128:name+=f'-T{a.target}'
        out=a.storage/'runs'/name
        if out.exists():
            result=json.loads((out/'guard.json').read_text())
            assert result['exit_code']==0 and result['guard_stop'] is None,'Prior failed cell requires review'
            continue
        model=a.storage/'models'/f'qwen-coder-{a.size}-{a.precision}'
        command=[sys.executable,'-m','research.phase_t0.guard','--out',str(out),
                 '--rss-gib','4','--swap-growth-gib','.5','--',sys.executable,'-u',
                 '-m','research.phase_t0.train','--model',str(model),'--out',str(out/'model'),
                 '--steps','3','--probe-length',str(length),'--layers',str(a.layers),
                 '--probe-target-length',str(a.target),
                 '--rank',str(a.rank),'--checkpoint','--memory-gib','4']
        result=subprocess.run(command)
        if result.returncode:
            print('Stopped matrix at failed/guarded cell',name,flush=True)
            raise SystemExit(result.returncode)

if __name__=='__main__':main()
