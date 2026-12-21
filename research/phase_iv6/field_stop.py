"""A scored public artifact was never returned to the solver. Replay just the visible stop."""
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iii.exchange import v, fingerprint, attach
from .coverage import digest, require, read

PIN = 'fb15a4e8f0e41a525a44fc05382099556440c116df9cf00cb472609655afadc9'
TRIAL = 'material46-1-a2pr_three_words_v1'


def replay(doc,slot,item,seen):
    meta = doc['task']
    require(doc['schema']=='field-observation-stop-1' and doc['slot']==slot and slot['trial']==TRIAL
            and doc['model']=='deepseek-flash' and doc['provider']=='deepseek'
            and doc['terminal']==dict(category='agent_incomplete',reward=None)
            and not {'submission','heldout','reserved'} & doc.keys()
            and meta['task_id']==slot['task'] and meta['deliverable']==item['file']
            and fingerprint(doc['initial']['spec.md'])==slot['spec']
            and fingerprint(doc['initial'][item['file']])==slot['initial'],'Changed incident')
    interrupted = []
    costs = []

    def evaluate(src,dest,role):
        interrupted.append((v.sha(src),dest.name,role))
        # Deliberately do not supply the result that was never observed.
        raise RuntimeError('Public observation unavailable')

    def send(i,body,timeout):
        call = doc['calls'][i-1]
        m = call['response']
        require(i==len(costs)+1 and v.api.digest(body)==call['request'] and m['model']==doc['model']
                and m['id'] not in seen,'Changed requests')
        seen.add(m['id'])
        costs.append(v.api.metering(m))
        return m

    stop = doc['stop']
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {k:root/k for k in ('spec.md',item['file'])}
        for k,path in files.items():
            path.write_bytes(doc['initial'][k].encode())
        session = v.start(root,meta,files,evaluate,v.Limits(**slot['limits']))
        attach(session,slot)
        times = iter(stop['clock'])
        end = v.solve(session,send,lambda:next(times))
        require(end==stop['reason']=='public_infrastructure' and not stop['submitted']
                and interrupted==[(doc['public']['source'],'public-04','public')]
                and doc['public']['delivered'] is False and session.trace==doc['trace']
                and session.trace[-1]['observation']['status']=='ENV_ERROR'
                and not session.trace[-1]['observation_delivered'] and next(times,None) is None
                and session.actions==stop['actions']==4 and session.tests==stop['tests']==1
                and len(doc['calls'])==len(costs)==session.request==3,'Changed error boundary')
    return dict(item,trial=TRIAL,model=doc['model'],provider=doc['provider'],reviewed=False,
                interrupted=True,category='public_infrastructure',stop=end,disposition='interrupted',
                source=None,candidate=False,submitted=False,untested=False,reward=None,repair=False,
                grade_seconds=None,requests=len(costs),seconds=doc['seconds'],first=None,actions=4,
                tokens=sum(t[2] for t in costs),output=sum(t[1] for t in costs),tests=1,edits=1,
                cache=sum(x['response']['usage']['prompt_cache_hit_tokens'] for x in doc['calls']),
                public_gap=False,**{k:slot[k] for k in
                    ('condition','task','limits','origin','initial','spec','verifier','feedback')})


def split(root,group,seen):
    path = root/'interruption.jsonl'
    require(digest(path)==PIN,'Changed interrupted observation')
    doc, = read(path)
    item,slot = group[0]
    record = replay(doc,slot,item,seen)
    return [*group[1:],(item,dict(slot,trial='supplement-'+TRIAL))],(record,doc)


def public_job(root):
    """One metered tool invocation without a delivered response or elapsed grade time."""
    path = root/'interruption.jsonl'
    require(digest(path)==PIN,'Changed interrupted job')
    doc, = read(path)
    event = doc['public']
    require(doc['slot']['trial']==TRIAL and event['delivered'] is False
            and set(event['logs'])=={'compile','sim-0-0-0'}
            and event['source']==doc['trace'][-1]['observation']['source_sha256'],
            'Wrong public job')
    return dict(trial=TRIAL,source=event['source'],phase='public-04',role='public',
                delivered=False,seconds=None,seal=event['record'],category=event['category'],
                evidence_file=path.name)
