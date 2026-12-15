"""One isolated file, no conversation shared across trials. Deterministic transcript audit."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import time

from environment.artifact_task.session_v4 import Session, save, sha
from .transport import require, solve, metering, LIMITS, digest


def read(path):
    return json.loads(path.read_text())


def start(folder, task, files, grade):
    work = folder/'work'
    work.mkdir()
    require(set(files)=={'spec.md',task['deliverable']},'Unexpected visible material')
    for name,src in files.items():
        (work/name).write_bytes(src.read_bytes())
        require(sha(work/name)==sha(src),'Workspace drift')
    session = Session
    if task.get('profile')=='package':
        from environment.package_session import Session as session
    if task.get('profile')=='finite':
        from environment.artifact_task.session_v6 import Session as session
    return session(task,work,folder/'session',grade,LIMITS['actions'],task.get('public_tests',LIMITS['tests']))


def run(folder, task, files, grader, provider, exchange):
    started = time.monotonic()
    def grade(src,dest,role):
        before = time.monotonic()
        result = grader.grade(src,dest,role)
        save(folder/(dest.name+'-timing.json'),dict(role=role,seconds=time.monotonic()-before))
        return result
    s = start(folder,task,files,grade)
    stop = solve(s,provider,exchange)
    save(folder/'stop.json',dict(stop=stop,actions=s.actions,submitted=s.submitted))
    result = s.finalize(True)
    save(folder/'terminal.json',result)
    if s.submitted:
        file = s.out/'submission'/s.filename
        held = grade(file,folder/'reserved','heldout')
        require(held['source_sha256']==sha(file)==result['source_sha256'],'Held-out binding')
        save(folder/'reserved.json',held)
    save(folder/'elapsed.json',dict(seconds=time.monotonic()-started))


def review(folder, task, files, grader, provider, replay):
    """Rebuild all model-visible requests and revalidate the original role-specific evidence."""
    archive = folder/'session'
    responses = []
    def exchange(i,body,timeout):
        event = read(folder/f'api-{i:02d}.json')
        require(digest(event['request'])==digest(body),'Altered public history')
        response = event['response']
        metering(response)
        responses.append(response)
        return response
    def grade(src,dest,role):
        path = archive/dest.name if role!='heldout' else folder/'reserved'
        result = replay(grader,path,role,sha(src))
        require(result['source_sha256']==sha(src),'Wrong grade source')
        return result
    with TemporaryDirectory() as tmp:
        s = start(Path(tmp),task,files,grade)
        stop = solve(s,provider,exchange,clock=lambda:0)
        require(read(folder/'stop.json')==dict(stop=stop,actions=s.actions,submitted=s.submitted)
                and len(list(folder.glob('api-*.json')))==len(responses),'Incomplete transcript')
        for name in ('session.json','native-interface.json','native-requests.json','native-calls.json','trace.json'):
            if (s.out/name).exists() or (archive/name).exists():
                require(sha(s.out/name)==sha(archive/name),'Trace mismatch '+name)
        def candidates(root):
            return {f.name:sha(f) for f in root.glob('candidate-*')}
        require(candidates(s.out)==candidates(archive),'Edit mismatch')
        final = s.finalize(True)
        require(final==read(folder/'terminal.json'),'Terminal replay mismatch')
        if s.submitted:
            src = s.out/'submission'/s.filename
            require(sha(src)==sha(archive/'submission'/s.filename)==final['source_sha256'],'Submission mismatch')
            require(grade(src,None,'heldout')==read(folder/'reserved.json'),'Held-out replay mismatch')
        else:
            require(not (archive/'submission').exists() and not (folder/'reserved.json').exists(),'Unexpected submission')
        require(sha(s.work/s.filename)==sha(folder/'work'/s.filename),'Workspace mismatch')
        return dict(requests=len(responses),actions=s.actions,submitted=s.submitted,tests=s.tests,
                    reported_tokens=sum(metering(r)[2] for r in responses),reward=final['reward'],
                    category=final['category'],source=final.get('source_sha256'),
                    server_models=sorted({r['model'] for r in responses}),stop=stop)
