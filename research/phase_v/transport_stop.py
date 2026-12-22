"""Reproduce the request prefix of a disconnected direct session without sending anything."""
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint,require
from research.phase_iii import exchange,reader
from .channels import v

SCHEMA = 'transport-stop-v1'


class IncompleteResponse(Exception):
    pass


def replay(doc,slot,seen):
    """Only complete replies are meterable. The final dispatch remains unresolved."""
    meta = dict(task_id=slot['task'],deliverable='target.sv')
    init = doc['initial']
    require(doc['schema']==SCHEMA and doc['slot']==slot and doc['task']==meta and
            slot['feedback']=='category' and doc['provider']=='deepseek' and
            doc['model']=='deepseek-flash' and doc['seconds'] is None and
            set(init)=={'target.sv','spec.md'} and fingerprint(init['spec.md'])==slot['spec']
            and fingerprint(init['target.sv'])==slot['initial'] and
            not {'submission','reserved','heldout','reference'} & doc.keys() and
            doc['terminal']==dict(reward=None,category='agent_incomplete'),'Invalid partial session')
    calls,tests = [],set()
    def send(i,body,timeout):
        require(i==len(calls)+1,'Reordered calls')
        if i>len(doc['calls']):
            require(doc['interruption']==dict(stage='response_incomplete',index=i,
                    request=v.api.digest(body),usage=None),'Unbound dispatch')
            raise IncompleteResponse()
        event = doc['calls'][i-1]
        msg = event['response']
        require(msg['id'] and msg['id'] not in seen and event['seconds']>=0 and
                msg['model']==doc['model'] and event['request']==v.api.digest(body) and
                not any(c['message'].get('reasoning_content') for c in msg['choices']),
                'Unqualified service receipt')
        seen.add(msg['id'])
        calls.append(msg)
        return msg

    def grade(src,dest,role):
        r = doc['public'][dest.name]
        require(role==r['evaluation_role']=='public' and dest.name not in tests and
                r['source_sha256']==v.sha(src),'Unbound public result')
        tests.add(dest.name)
        return r

    with TemporaryDirectory() as temp:
        root = Path(temp)
        files = {name:root/name for name in init}
        for name,path in files.items():
            path.write_bytes(init[name].encode())
        s = v.start(root,meta,files,grade,v.Limits(**slot['limits']))
        exchange.attach(s,slot)
        try:
            v.solve(s,send,lambda:0)
        except IncompleteResponse:
            require(not s.submitted and s.trace==doc['trace'] and len(doc['calls'])==len(calls)
                    and len(tests)==s.tests and tests==set(doc['public'])==set(doc['times'])
                    and all(t['role']=='public' and t['seconds']>0 for t in doc['times'].values()),
                    'Inconsistent interrupted trace')
        else:
            raise ValueError('No interrupted dispatch')
    n = sum(v.api.metering(msg)[2] for msg in calls)
    why = 'response_incomplete'
    require(doc['audit']==dict(starts=1,requests=len(calls),actions=s.actions,tests=s.tests,
                submitted=False,source=None,stop=why,reward=None,category='agent_incomplete',
                tokens=n,server_models=[doc['model']]),'Interrupted accounting mismatch')
    first = next((e['observation']['status'] for e in doc['trace']
                  if e['executed'] and e['action']['tool']=='test'),'NONE')
    return dict(reader.signals(doc),trial=slot['trial'],condition=slot['condition'],task=slot['task'],
                disposition='interrupted',tokens=n,output=sum(r['usage']['completion_tokens'] for r in calls),
                cache=sum(r['usage']['prompt_cache_hit_tokens'] for r in calls),requests=len(calls),
                submitted=False,source=None,reward=None,category='agent_incomplete',stop=why,
                repair=False,reviewed=False,candidate=False,interrupted=True,untested=False,
                first=first,public_gap=False,seconds=None,missing_responses=1,
                grade_seconds=sum(x['seconds'] for x in doc['times'].values()),limits=slot['limits'])
