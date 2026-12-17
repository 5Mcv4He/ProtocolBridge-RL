"""Account for an HTTP 429 or unanswered request without resending a request or imputing usage."""
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from research.cross_model_v1 import episode
from research.cross_model_v1.episode import read,sha
from research.cross_model_v1.transport import MODELS,digest,metering,require,solve


class Rejected(Exception):
    pass


def allowance(body):
    # Match the controller's conservative pre-send envelope. Not observed tokens.
    prompt=len(json.dumps(body,ensure_ascii=False).encode())+4096
    output=body['max_tokens']
    require(type(output) is int and 0<output<=7000,'Wrong output limit')
    return dict(prompt=prompt,output=output,tokens=prompt+output)


def service_status(notice):
    if notice.get('status')==429 and 'error' not in notice:
        return 'provider_rate_limit'
    require('status' in notice and notice['status'] is None and notice.get('error')=='read_timeout'
            and 'usage' in notice and notice['usage'] is None and notice.get('log'),
            'Unrecognized service interruption')
    return 'provider_read_timeout'


def notice(row):
    fields = [k for k in ('refused','unanswered') if k in row]
    if not fields:
        return None
    require(len(fields)==1, 'Ambiguous service interruption')
    entry = row[fields[0]]
    category = service_status(entry)
    require(category==row['category'] and (fields[0]=='refused')==(category=='provider_rate_limit'),
            'Wrong service stop type')
    return entry


def replay(task,files,provider,send,grade,trace,missing):
    with TemporaryDirectory() as temp:
        s=episode.start(Path(temp),task,files,grade)
        seen=[]
        def dispatch(i,body,timeout):
            if i!=missing['index']:
                return send(i,body,timeout)
            require(missing['request']==digest(body) and missing['reserve']==allowance(body)
                    and service_status(missing) and missing['usage'] is None,'Wrong rejected request')
            seen.append(i)
            raise Rejected()
        try:
            solve(s,provider,dispatch,clock=lambda:0)
        except Rejected:
            pass
        require(seen and s.trace==trace and not s.submitted and trace
                and not trace[-1]['observation_delivered'],'Unverified stop or invented feedback')
        return sha(s.work/s.filename)


def review(d,log):
    events=sorted(d.glob('api-*.json'))
    stop=read(d/'review-required.json')
    require(stop['error'] in ('HTTPError','TimeoutError') and len(events)>=2 and
            events==[d/f'api-{i:02d}.json' for i in range(1,len(events)+1)],'Wrong service interruption')
    last=read(events[-1])
    tail = log.read_text().strip().split('Traceback')[-1]
    require(set(last)=={'request','started'} and last['started']<=stop['time']
            and abs(log.stat().st_mtime-stop['time'])<10 and 'transport.py' in tail,
            'Missing provider interruption evidence')
    result = dict(index=len(events), request=digest(last['request']), started=last['started'],
                  usage=None, reserve=allowance(last['request']), log=sha(log))
    if stop['error']=='TimeoutError':
        require(tail.endswith('TimeoutError: The read operation timed out')
                and all(s in tail for s in ('http/client.py','_read_status','ssl.py'))
                and stop['time']-last['started']>=180,
                'No proof of full timeout awaiting response headers')
        return dict(result,status=None,error='read_timeout')
    require(tail.endswith('urllib.error.HTTPError: HTTP Error 429: Too Many Requests'),
            'Missing provider refusal evidence')
    # Preserve the key order of existing frozen receipts.
    return dict(index=len(events),request=digest(last['request']),started=last['started'],
                status=429,usage=None,reserve=allowance(last['request']),log=sha(log))


def probe_cost(path):
    obj=read(path)
    require(obj['test']=='availability only' and obj['request']['model']==MODELS['qwen']
            and obj['response']['model']==MODELS['qwen'] and obj['ended']>=obj['started'],
            'Invalid availability check')
    p,o,t=metering(obj['response'])
    return Counter(prompt=p,output=o,tokens=t,requests=1)


def meter(root,provider,stops):
    """For budget admission only. Keep the provisional reserve out of reported usage."""
    total=Counter()
    for folder in root.glob(provider+'-*'):
        if not folder.is_dir():
            continue
        total['starts']+=1
        for path in folder.glob('api-*.json'):
            event=read(path)
            if 'response' not in event:
                reject=stops.get(folder.name)
                require(reject and path.name==f"api-{reject['index']:02d}.json"
                        and service_status(reject) and reject['started']==event['started']
                        and reject['request']==digest(event['request'])
                        and reject['reserve']==allowance(event['request']),'Unresolved request')
                total.update(reject['reserve'])
                total['pending_costs']+=1
            else:
                p,o,t=metering(event['response'])
                total.update(prompt=p,output=o,tokens=t,requests=1)
    return total
