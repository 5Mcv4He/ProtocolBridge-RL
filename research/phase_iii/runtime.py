"""Use Phase II native tools unmodified. Replay solver and evaluator receipts separately."""
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from research.phase_ii import intervention as v
from research.phase_ii.audit import require
from .feedback import explain


def run(folder,task,files,grade,slot,exchange,clock=time.monotonic):
    limits=v.Limits(**slot['limits'])
    require(task['task_id']==slot['task'] and v.sha(files['spec.md'])==slot['spec']
            and v.sha(files[task['deliverable']])==slot['initial'],'Wrong starting files')
    stamps=[]
    def now():
        stamps.append(clock())
        return stamps[-1]
    s=v.start(folder,task,files,grade,limits)
    explain(s,slot['feedback'])
    stop=v.solve(s,exchange,now)
    v.save(folder/'stop.json',dict(reason=stop,submitted=s.submitted,actions=s.actions,
                                   tests=s.tests,clock=stamps))
    terminal=s.finalize(True)
    v.save(folder/'terminal.json',terminal)
    if s.submitted:
        path=s.out/'submission'/s.filename
        reserved=grade(path,folder/'reserved','heldout')
        require(v.sha(path)==terminal['source_sha256']==reserved['source_sha256'],'Role drift')
        v.save(folder/'reserved.json',reserved)
    return s


def audit(folder,task,files,grader,replay,slot):
    responses=[]
    def exchange(i,body,timeout):
        event=v.read(folder/f'api-{i:02d}.json')
        require(event['request']==body,'Request drift')
        responses.append(event['response'])
        return responses[-1]
    def grade(path,dest,role):
        d=folder/'reserved' if role=='heldout' else folder/'session'/dest.name
        result=replay(grader,d,role,v.sha(path))
        require(result['source_sha256']==v.sha(path),'Wrong returned file')
        return result
    stop=v.read(folder/'stop.json')
    stamps=stop['clock']
    require(stamps==sorted(stamps),'Clock drift')
    clock=iter(stamps)
    with TemporaryDirectory() as t:
        tmp=Path(t)
        s=run(tmp,task,files,grade,slot,exchange,lambda:next(clock))
        for p in tmp.rglob('*'):
            if p.is_file():
                require(v.sha(p)==v.sha(folder/p.relative_to(tmp)),'Replay drift '+p.name)
        require(next(clock,None) is None and len(responses)==len(list(folder.glob('api-*.json')))
                ==len({r['id'] for r in responses}),'Orphan calls')
        require({p.name for p in (folder/'session').glob('public-*')}==
                {f"public-{a['action_index']:02d}" for a in s.trace
                 if a['executed'] and a['action']['tool']=='test'},'Unbound public grade')
        for pattern in ('candidate-*',):
            require({f.name for f in s.out.glob(pattern)}==
                    {f.name for f in (folder/'session').glob(pattern)},'Unbound artifact')
        require(all((folder/p).exists()==s.submitted for p in
                    ('session/submission','session/terminal','reserved','reserved.json')),'Orphan grade')
        result=v.read(folder/'terminal.json')
        return dict(starts=1,requests=len(responses),actions=s.actions,tests=s.tests,
                    submitted=s.submitted,source=result.get('source_sha256'),stop=stop['reason'],
                    reward=result['reward'],category=result['category'],
                    tokens=sum(v.api.metering(z)[2] for z in responses),
                    server_models=sorted({z['model'] for z in responses}))
