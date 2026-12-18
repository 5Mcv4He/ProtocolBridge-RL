"""Optional SDK executor for already validated public actions; no provider or filesystem tools."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

from .exchange import require,v


@contextmanager
def worker(python):
    started = monotonic()
    with TemporaryDirectory(dir='/tmp') as tmp,socket.socket(socket.AF_UNIX) as server:
        root = Path(tmp)
        server.bind(str(root/'actions'))
        server.listen(1)
        server.settimeout(1)
        entry = Path(__file__).resolve().with_name('tool_worker.py')
        proc = subprocess.Popen([str(python.absolute()),'-I',str(entry)],cwd=tmp,
            stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,
            env=dict(PATH=os.defpath,HOME=tmp,TMPDIR=tmp,DEEPSEEK_API_KEY='offline-only'))
        try:
            while True:
                require(proc.poll() is None and monotonic()-started<85,'Worker unavailable')
                try:
                    client,_ = server.accept()
                    break
                except socket.timeout:
                    continue
            with client,client.makefile('rwb') as pipe:
                client.settimeout(30)
                def send(packet):
                    raw = json.dumps(packet,ensure_ascii=False).encode()
                    require(len(raw)<262144,'Exceeded transport limit')
                    pipe.write(raw+b'\n')
                    pipe.flush()
                def receive():
                    raw = pipe.readline(262145)
                    require(raw.endswith(b'\n') and len(raw)<=262144,'Missing SDK response')
                    return json.loads(raw)
                require(receive()==dict(tools=['edit','read','submit','test']),'Tool drift')
                yield send,receive,monotonic()-started
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        require(proc.returncode==0,'Abnormal worker exit')


def attach(session,link,records):
    send,receive,_ = link
    base = session.handle

    def execute(action):
        if not action or session.done:
            return base(action)
        packet = dict(id=f'op{len(records)+1}',name=action['tool'],
                      args={k:d for k,d in action.items() if k!='tool'})
        before = monotonic()
        send(packet)
        require(receive()==packet,'Changed SDK operation')
        dispatch = monotonic()
        obs = base(action)
        finish = monotonic()
        send(dict(id=packet['id'],observation=obs))
        require(receive()==dict(id=packet['id'],returned=obs),'Changed SDK observation')
        records.append(dict(action=session.actions,packet=v.api.digest(packet),
                            observation=v.api.digest(obs),transport=monotonic()-finish+dispatch-before))
        return obs
    session.handle = execute
