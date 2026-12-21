"""Append-only work journal. One process group per job under the local T0 watchdog."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from research.phase_t0.audit import dump, file_digest
from research.phase_t0.guard import snapshot


def read(path):
    return json.loads(path.read_text())


def launch(a):
    with (a.storage/'serial.lock').open('a') as lock, (a.storage/'journal.jsonl').open('a') as journal:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        os.nice(10)
        execute(a,journal)


def execute(a,journal):
    plan=read(a.plan)
    plan_id=file_digest(a.plan)
    baseline=snapshot(a.storage)
    def event(status,job,**fields):
        record=dict(time=time.time(),status=status,job=job,plan=plan_id,**fields)
        journal.write(json.dumps(record)+'\n')
        journal.flush()
        print(record,flush=True)
    for job in plan['jobs']:
        name=job['name']
        path=a.storage/'runs'/name
        if path.exists():
            receipt=read(path/'done.json')
            assert receipt['job']==job and receipt['plan']==plan_id and read(path/'guard.json')['exit_code']==0
            assert file_digest(path/'model/result.json')==receipt['result']
            continue
        assert file_digest(a.plan)==plan_id
        snap=snapshot(a.storage)
        if (snap['kernel_pressure']!=1 or snap['available']<job.get('min_gib',3.3)*1024**3 or
            snap['swap']-baseline['swap']>.5*1024**3 or snap['disk_free']<8*1024**3 or
            shutil.disk_usage(Path.home()).free<5*1024**3 or snap['response_seconds']>0.5):
            event('preflight_stop',name,sample=snap)
            raise SystemExit(2)
        for file,sha in plan['pins'].items():
            assert file_digest(Path(file))==sha,(file,'frozen artifact changed')
        module=job['module']
        assert module in ('fit','score','online','probe')
        command=[sys.executable,'-m','research.phase_t0.guard','--out',str(path),
                 '--rss-gib','4','--swap-growth-gib','.375','--',sys.executable,'-u',
                 '-m','research.phase_t1.'+module,*job['args'],'--out',str(path/'model')]
        event('start',name,pid=os.getpid(),module=module)
        process=subprocess.run(command)
        if process.returncode or not (path/'model/result.json').exists():
            event('stop',name,code=process.returncode)
            raise SystemExit(process.returncode or 1)
        receipt=dict(job=job,result=file_digest(path/'model/result.json'),plan=plan_id)
        dump(path/'done.json',receipt)
        event('done',name,result=receipt['result'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('storage',type=Path)
    p.add_argument('plan',type=Path)
    launch(p.parse_args())
