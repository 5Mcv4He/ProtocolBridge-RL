"""Fixed command worker. No compilation result survives the job boundary."""
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    config=json.loads(Path('config.json').read_text())
    entry=Path(config['eda_env_script'])
    out=Path('grade')
    out.mkdir()
    builds=[]
    runs=[]
    def invoke(label,cmd,cwd,timeout):
        if sha(entry)!=config['environment_entry_sha256']:
            raise RuntimeError('Environment drift')
        line=('source '+shlex.quote(str(entry))+' || exit 125; ulimit -v 4194304; '
              'ulimit -f 131072; exec timeout -k 5 '+str(timeout)+' '+' '.join(map(shlex.quote,cmd)))
        t=time.monotonic()
        result=subprocess.run(['/bin/bash','-lc',line],cwd=str(cwd),stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT,timeout=timeout+20)
        seconds=time.monotonic()-t
        log=out/(label+'.log')
        log.write_bytes(result.stdout)
        return dict(exit=result.returncode,seconds=seconds,stdout=sha(log))

    def commit():
        (out/'run.json').write_text(json.dumps(dict(builds=builds,runs=runs)))

    for i,h in enumerate(config['vectors']):
        if not i or not config['reuse']:
            work=Path('compile-'+str(i))
            work.mkdir()
            for name,key in [('monitor.sv','bench'),('candidate.sv','source')]:
                (work/name).write_bytes(Path(name).read_bytes())
                if sha(work/name)!=config[key]:
                    raise RuntimeError('Bound source changed')
            rec=invoke('build-'+str(len(builds)),['vcs','-full64','-sverilog','-timescale=1ns/1ps',
                       'monitor.sv','candidate.sv','-top','monitor','-o','simv'],work,120)
            builds.append(rec)
            if rec['exit']:
                commit()
                return
            rec['binary']=sha(work/'simv')
        (work/'input.mem').write_bytes(Path('vectors-'+str(i)).read_bytes())
        binary=sha(work/'simv')
        if sha(work/'input.mem')!=h or binary!=builds[-1]['binary']:
            raise RuntimeError('Bound input or executable changed')
        record=invoke('sim-'+str(i),['./simv'],work,30)
        runs.append(dict(record,binary=binary,vectors=h))
        commit()
        if record['exit']:
            return


if __name__=='__main__':
    main()
