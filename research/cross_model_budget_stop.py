"""Reconstruct a request refused by the phase-study budget check before transport."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from research.bridge_phase.generate import Grader,development,generate
from research.bridge_phase.window import status
from research.cross_model_v1 import campaign as c,episode,exchange
from research.cross_model_v1.episode import read,sha
from research.cross_model_v1.transport import require,solve,metering,digest,MODELS


class Boundary(Exception):
    pass


def interruption(aux):
    path=aux/'scope.json'
    plan=read(path)
    requested=plan['schedule'][-1]
    provider=requested['provider']
    folder=aux/requested['trial']
    require(read(folder/'slot.json')==dict(scope=sha(path),slot=requested)
            and not any((folder/k).exists() for k in ('stop.json','completion.json','terminal.json','session/submission')),
            'Different interruption point')
    total=0
    for other in plan['schedule'][:-1]:
        require(status(aux,other,sha(path))=='sealed','Missing earlier attempt')
        if other['provider']==provider:
            trial=aux/other['trial']
            exchange.replay(read(trial/'projection.json'))
            total+=read(trial/'result.json')['reported_tokens']
    trace=read(folder/'session/trace.json')
    raw=sorted(folder.glob('api-*.json'))
    responses=[]
    grade=Grader(development())
    def send(i,body,timeout):
        nonlocal total
        if i>len(raw):
            estimated_input=len(json.dumps(body,ensure_ascii=False).encode())+4096
            request_bound=estimated_input+body['max_tokens']
            require(total<plan['per_provider_tokens']<total+request_bound,
                    'Does not reproduce pre-send token limit')
            raise Boundary(request_bound)
        event=read(raw[i-1])
        v=event['response']
        require(raw[i-1].name==f'api-{i:02d}.json' and digest(event['request'])==digest(body)
                and v['model']==MODELS[provider] and event['started']<=event['ended'],'Incomplete history')
        total+=metering(v)[2]
        r={k:v[k] for k in ('model','system_fingerprint','created','choices','usage') if k in v}
        r['id']=digest(v['id'])
        responses.append(dict(request=digest(body),started=event['started'],
                              seconds=event['ended']-event['started'],response=r))
        return v
    def oracle(src,dest,role):
        require(role=='public','No terminal')
        value=grade.grade(src,dest,role)
        require(value==read(folder/'session'/dest.name/'result.json'),'Different public receipt')
        return value
    with TemporaryDirectory() as tmp:
        start=Path(tmp)/'starter'
        info=generate(start,requested['arm'])
        require(info in plan['conditions'] and read(folder/'plan.json')==dict(scope=sha(path),condition=info),
                'Changed initial condition')
        files={p.name:p for p in start.iterdir()}
        session=episode.start(Path(tmp),info['task'],files,oracle)
        try:
            solve(session,provider,send,clock=lambda:0)
        except Boundary as stop:
            bound=stop.args[0]
        else:
            raise ValueError('No matching interruption')
        require(session.trace==trace and len(responses)==len(raw)>0 and not session.submitted
                and sha(session.work/session.filename)==sha(folder/'work'/session.filename),
                'Unmatched interrupted work')
    return dict(schema='pre-send-budget-stop-v1',trial=requested['trial'],provider=provider,
                plan=sha(path),evidence=digest(c.evidence_files(folder)),category='phase_token_reserve',
                reward=None,submitted=False,trace=trace,requests=responses,prior_and_current_tokens=total,
                next_request_reserve=bound,limit=plan['per_provider_tokens'],unsent_requests=1)
