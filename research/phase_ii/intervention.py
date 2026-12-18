"""Controlled interventions for the four-tool, single-artifact environment."""
from dataclasses import asdict, dataclass
import json
from hashlib import sha256
from tempfile import TemporaryDirectory
from pathlib import Path
import time

from environment.artifact_task.session_v4 import Session, sha, save
from environment.artifact_task.session_v6 import Session as Finite
from environment.package_session import Session as Package
from research.cross_model_v1 import transport as api
from research.cross_model_v1.episode import read
from .audit import require


@dataclass(frozen=True)
class Limits:
    tests: int
    status: bool
    actions: int = 20
    requests: int = 20
    output: int = 7000
    seconds: int = 900
    public_compiles: int = 10
    tool_seconds: int = 720
    token_stop: int = 350000

    def __post_init__(self):
        require(type(self.status) is bool and all(type(n) is int and n>0
                for k,n in asdict(self).items() if k!='status'), 'Expected positive integer limits')
        require(self.tests<self.actions<=20 and self.requests<=20 and self.output<=7000,
                'Outside qualified native interface')


def arm(original, label):
    require(label in ('A','B','C','D') and original in (2,4),'Unknown experimental cell')
    return Limits(tests=original+(2 if label in ('B','D') else 0),status=label in ('C','D'))


class Revisions:
    """Called inside the session, before the controller hashes the returned observation."""
    def handle(self, action):
        if self.done:
            return super().handle(action)
        obs = super().handle(action)
        if self.limits.status:
            history = [dict(action=x['action_index'],revision=x['observation']['source_sha256'],
                            result=x['observation']['status']) for x in self.trace
                       if x['executed'] and x['action']['tool']=='test']
            current = sha(self.work/self.filename)
            obs['workspace'] = dict(
                current=current, last_tested=history[-1]['revision'] if history else None,
                last_passing=next((t['revision'] for t in reversed(history) if t['result']=='PASS'),None),
                current_public_result=next((t['result'] for t in reversed(history)
                                            if t['revision']==current),None),
                actions_left=self.max_actions-self.actions, tests_left=self.max_tests-self.tests,
                requests_left=self.limits.requests-self.request, public_history=history)
            save(self.out/'trace.json',self.trace)
        return obs


class FiniteTrial(Revisions,Finite):
    pass


class PackageTrial(Revisions,Package):
    pass


class Trial(Revisions,Session):
    pass


def start(folder, task, files, grade, limits):
    key = task['deliverable']
    require(set(files)=={'spec.md',key} and key==Path(key).name and key!='spec.md','Unexpected material')
    work = folder/'work'
    work.mkdir()
    for name,path in files.items():
        (work/name).write_bytes(path.read_bytes())
        require(sha(work/name)==sha(path),'Changed public bytes')
    cls = {None:Trial,'finite':FiniteTrial,'package':PackageTrial}[task.get('profile')]
    s = cls(task,work,folder/'session',grade,limits.actions,limits.tests)
    s.limits=limits
    s.request=0
    save(folder/'intervention.json',dict(version='revision-study-v1',limits=asdict(limits),
         task=task,files={k:sha(p) for k,p in files.items()}))
    return s


def solve(s, exchange, clock=time.monotonic):
    """Meter at dispatch boundaries. In-flight calls keep their own hard timeouts."""
    budget=s.limits
    controller=api.Controller(s,budget.requests)
    prompt=api.prompt(s.filename,s.max_actions,s.max_tests).replace(
        f'At most {s.max_actions} model requests',f'At most {budget.requests} model requests')
    history=[dict(role='user',content=prompt)]
    prior=[]
    tokens=0
    started=clock()
    tool_time=0
    for step in range(1,budget.requests+1):
        left=budget.seconds-(clock()-started)
        if left<1:
            return 'time_limit'
        if tokens>=budget.token_stop:
            return 'token_limit'
        s.request=step
        gate=controller.dispatch(dict(kind='model_request',call_id=f'request-{step}',
                                      request_index=step,prior_tool_results=prior))
        require(not gate['stop'],'Denied request')
        body=api.payload('deepseek',history.copy(),s.filename)
        body['max_tokens']=budget.output
        response=exchange(step,body,min(left,180))
        require(response.get('model') and response.get('id'),'Missing provider identity')
        tokens+=api.metering(response)[2]
        controller.response_received(dict(type='assistant/message',seq=step,
                                     data=dict(step=step,turn=1,usage=response['usage'])))
        batch,message=api.calls(response)
        if not batch:
            return response['choices'][0]['finish_reason']
        ids=[x['id'] for x in batch]
        require(all(isinstance(i,str) and 0<len(i)<=256 for i in ids)
                and len(set(ids))==len(ids) and not controller.ids.intersection(ids),'Call identity')
        history.append(message)
        for call in batch:
            before=clock()
            if before-started>=budget.seconds:
                return 'time_limit'
            f=call['function']
            # One slot reserved per public test, even for invalid source. This applies
            # only to profiles with at most one compilation per test.
            if f['name']=='test' and s.tests<s.max_tests and s.tests>=budget.public_compiles:
                return 'compile_limit'
            if tool_time>=budget.tool_seconds:
                return 'tool_time_limit'
            reply=controller.dispatch(dict(kind='tool_request',call_id=call['id'],
                                           name=f['name'],arguments=f['arguments']))
            tool_time+=clock()-before
            obs=reply['observation']
            if obs.get('status')=='ENV_ERROR':
                return 'public_infrastructure'
            if reply['stop']:
                return 'submitted' if s.submitted else 'action_limit'
            text=json.dumps(obs,ensure_ascii=False,separators=(',',':'))
            if f['name'] not in ('read','edit','test','submit'):
                text='Error: '+text
            history.append(dict(role='tool',tool_call_id=call['id'],content=text))
            controller.returned(call['id'])
            prior.append(dict(call_id=call['id'],text_sha256=sha256(text.encode()).hexdigest()))
    return 'request_limit'


def execute(folder, task, files, grade, limits, exchange, clock=time.monotonic):
    stamps=[]
    def timed():
        stamps.append(clock())
        return stamps[-1]
    s=start(folder,task,files,grade,limits)
    stop=solve(s,exchange,timed)
    save(folder/'stop.json',dict(reason=stop,submitted=s.submitted,actions=s.actions,
                                 tests=s.tests,clock=stamps))
    terminal=s.finalize(True)
    save(folder/'terminal.json',terminal)
    if s.submitted:
        path=s.out/'submission'/s.filename
        result=grade(path,folder/'reserved','heldout')
        require(sha(path)==result['source_sha256']==terminal['source_sha256'],'Evaluation role drift')
        save(folder/'reserved.json',result)
    return s


def audit(folder, task, files, grader, replay, limits):
    """No requests or new grades. Require the exact visible history and every grader receipt."""
    responses=[]
    def exchange(step,body,timeout):
        rec=read(folder/f'api-{step:02d}.json')
        require(api.digest(rec['request'])==api.digest(body),'Public history drift')
        responses.append(rec['response'])
        return rec['response']
    def grade(path,dest,role):
        d=folder/'reserved' if role=='heldout' else folder/'session'/dest.name
        result=replay(grader,d,role,sha(path))
        require(result['source_sha256']==sha(path),'Grader source drift')
        return result
    stop=read(folder/'stop.json')
    times=stop['clock']
    require(times==sorted(times),'Nonmonotonic clocks')
    clock=iter(times)
    with TemporaryDirectory() as tmp:
        out=Path(tmp)
        s=execute(out,task,files,grade,limits,exchange,lambda:next(clock))
        for p in out.rglob('*'):
            if p.is_file():
                require(sha(p)==sha(folder/p.relative_to(out)),'Replay file drift '+p.name)
        require(len(responses)==len(list(folder.glob('api-*.json')))
                ==len({z['id'] for z in responses}) and next(clock,None) is None,'Orphan event')
        require({p.name for p in (folder/'session').glob('candidate-*')}==
                {p.name for p in s.out.glob('candidate-*')}, 'Extra edits')
        require({p.name for p in (folder/'session').glob('public-*')}==
                {f"public-{x['action_index']:02d}" for x in s.trace if x['executed']
                 and x['action']['tool']=='test'},'Extra public grade')
        require(all((folder/p).exists()==s.submitted for p in
                    ('session/submission','session/terminal','reserved','reserved.json')),'Unexpected grade')
        final=read(folder/'terminal.json')
        return dict(starts=1,requests=len(responses),actions=s.actions,tests=s.tests,
                    submitted=s.submitted,source=final.get('source_sha256'),stop=stop['reason'],
                    reward=final['reward'],category=final['category'],
                    tokens=sum(api.metering(z)[2] for z in responses),
                    server_models=sorted({z['model'] for z in responses}))


def baseline(data):
    """Replay a sealed historical DeepSeek transcript without a new model or verifier call."""
    task=data['task']
    require(data['provider']=='deepseek' and data['feedback']=='category','Unsupported baseline')
    def send(step,body,timeout):
        event=data['requests'][step-1]
        require(api.digest(body)==event['request'],'Changed public history')
        return event['response']
    def grade(path,dest,role):
        result=data['public'][dest.name]
        require(role=='public' and result['source_sha256']==sha(path),'Different candidate')
        return result
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)
        files={}
        for name in ('spec.md',task['deliverable']):
            files[name]=folder/name
            files[name].write_text(data['initial'][name])
        s=start(folder,task,files,grade,arm(task.get('public_tests',4),'A'))
        stop=solve(s,send,lambda:0)
        require(stop==data['audit']['stop'] and s.trace==data['trace']
                and s.request==len(data['requests']), 'Different termination or feedback')
        return s.actions


if __name__=='__main__':
    from .report import load, STUDY
    rows,_=load()
    batch=[r for r in rows if r['provider']=='deepseek' and r['reviewed']]
    actions=[baseline(read(STUDY/'training'/(r['trial']+'.json'))) for r in batch]
    print(dict(transcripts=len(actions),actions=sum(actions)))
