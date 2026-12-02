"""Trusted source-bound SSH jobs reusable by engineering-domain adapters.

No task verdict is inferred here. Transport records the remote release before
upload, starts it once, and collects that same handle. Only the adapter decides
which artifacts and semantic checks are required. Solver input is never a
command, module name, deployment path, or archive selection.
"""
import hashlib
import io
import json
import re
import shlex
import subprocess
import tarfile
import time
import uuid
from pathlib import Path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path,value):
    path=Path(path);tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value,indent=2)+'\n');tmp.replace(path)


def relative(name):
    if not isinstance(name,str):raise ValueError('Text artifact path required')
    p=Path(name)
    if not name or p.is_absolute() or '..' in p.parts or str(p)!=name or any(c in name for c in '\x00\n\r'):
        raise ValueError('Normalized relative artifact path required')
    return name


class Transport:
    def __init__(self,config):
        self.config=Path(config).resolve();self.config_sha256=sha(self.config)
        self.cfg=json.loads(self.config.read_text())
        for key in ('host','ssh_config','remote_root'):
            v=self.cfg.get(key)
            if not isinstance(v,str) or not v or any(c in v for c in '\x00\n\r'):raise ValueError('Missing deployment value')
        if not self.cfg['remote_root'].startswith('/'):raise ValueError('Absolute execution root required')

    def check(self):
        if sha(self.config)!=self.config_sha256:raise ValueError('Deployment configuration changed')

    def remote(self,command,data=None,timeout=40):
        self.check()
        p=subprocess.run(['ssh','-F',self.cfg['ssh_config'],self.cfg['host'],'bash -lc '+shlex.quote(command)],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
        if p.returncode:raise RuntimeError('Remote transport failed, exit '+str(p.returncode))
        return p.stdout

    def launch(self,files,module,args,out,identity):
        self.check();out=Path(out)
        if (out/'deployment.json').exists():raise ValueError('Existing job: collect instead of relaunch')
        if not re.fullmatch(r'[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+',module):raise ValueError('Trusted module identity required')
        if not all(isinstance(a,str) and '\x00' not in a for a in args):raise ValueError('Typed trusted arguments required')
        if any(relative(n)!=n or not isinstance(v,bytes) for n,v in files.items()):raise ValueError('Invalid deployment file')
        if 'request.json' in files:raise ValueError('Reserved identity artifact')
        release=self.cfg['remote_root']+'/engineering-job-'+uuid.uuid4().hex
        request=dict(schema='frozen-engineering-job-v1',identity=identity,module=module,args=args,
                     files={n:hashlib.sha256(v).hexdigest() for n,v in files.items()})
        save(out/'deployment.json',dict(release=release,config_sha256=self.config_sha256,request=request))
        probe="import shutil;from pathlib import Path;busy=[]\nfor p in Path('/proc').glob('[0-9]*/comm'):\n try:\n  if p.read_text().strip() in ('simv','vcs','vcs1','dc_shell','fm_shell'):busy.append(p.parent.name)\n except FileNotFoundError:pass\nassert not busy;assert shutil.disk_usage("+repr(self.cfg['remote_root'])+").free>=4*1024**3"
        self.remote('python3 -c '+shlex.quote(probe))
        payload=dict(files);payload['request.json']=(json.dumps(request,indent=2)+'\n').encode()
        blob=io.BytesIO()
        with tarfile.open(fileobj=blob,mode='w:gz') as tar:
            for n,raw in payload.items():
                info=tarfile.TarInfo(n);info.size=len(raw);tar.addfile(info,io.BytesIO(raw))
        self.remote('umask 077; mkdir '+shlex.quote(release)+' && tar -xzf - -C '+shlex.quote(release),blob.getvalue(),90)
        # An interrupted observation is never permission to launch a replacement.
        self.remote('cd '+shlex.quote(release)+' && python3 -m environment.durable_job',json.dumps(dict(name='grade',module=module,args=args)).encode())
        return request

    def collect(self,out,artifacts,identity,max_wait=1250):
        self.check();out=Path(out);d=json.loads((out/'deployment.json').read_text())
        if d['config_sha256']!=self.config_sha256 or d['request']['identity']!=identity:raise ValueError('Recovery identity changed')
        release=d['release']
        suffix=release[len(self.cfg['remote_root']+'/engineering-job-'):]
        if release!=self.cfg['remote_root']+'/engineering-job-'+suffix or not re.fullmatch('[0-9a-f]{32}',suffix):raise ValueError('Unexpected recovery location')
        for name in artifacts:relative(name)
        started=time.monotonic()
        while True:
            state=json.loads(self.remote('cat '+shlex.quote(release+'/.jobs/grade/state.json')))
            if state['status']=='finished':break
            if time.monotonic()-started>max_wait:raise TimeoutError('Collection bound; recover existing job explicitly')
            pid=state.get('pid');proc_start=state.get('proc_start')
            if type(pid)!=int or not str(proc_start).isdigit():raise RuntimeError('Missing live handle identity')
            # Recheck the exact process, not just a stale state file.
            code="from pathlib import Path;p=Path('/proc/%d/stat');print(p.exists() and p.read_text().rsplit(')',1)[1].split()[19]==%r)"%(pid,str(proc_start))
            if self.remote('python3 -c '+shlex.quote(code)).strip()!=b'True':
                state=json.loads(self.remote('cat '+shlex.quote(release+'/.jobs/grade/state.json')))
                if state['status']=='finished':break
                raise RuntimeError('Recorded process handle no longer matches; retain job for recovery')
            print(json.dumps(dict(status='engineering_grade_running',role=identity.get('role'),elapsed_seconds=round(time.monotonic()-started))),flush=True)
            time.sleep(15)
        save(out/'job.json',state)
        names=['request.json']+list(artifacts)
        code="import os,subprocess;from pathlib import Path\nif not Path('evidence.tgz').exists():\n subprocess.run(['tar','--exclude=build','--exclude=__pycache__','-czf','evidence.part']+"+repr(names)+",check=True)\n os.replace('evidence.part','evidence.tgz')"
        digest=self.remote('cd '+shlex.quote(release)+' && python3 -c '+shlex.quote(code)+' && sha256sum evidence.tgz',timeout=90).decode().split()[0]
        raw=self.remote('cat '+shlex.quote(release+'/evidence.tgz'),timeout=90)
        if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Evidence transfer mismatch')
        archive=out/'evidence.tgz'
        if archive.exists() and sha(archive)!=digest:raise ValueError('Different recovered evidence')
        if not archive.exists():archive.write_bytes(raw)
        target=out/'evidence'
        if not target.exists():
            target.mkdir()
            with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
                for member in tar.getmembers():
                    if not (member.isfile() or member.isdir()):raise ValueError('Unsupported archive member')
                    relative(member.name)
                tar.extractall(str(target))
        if json.loads((target/'request.json').read_text())!=d['request']:raise ValueError('Executed request differs')
        return target,state,digest
