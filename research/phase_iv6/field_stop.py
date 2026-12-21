"""Replay only the public results delivered before each interruption."""
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iii.exchange import v, fingerprint, attach
from .coverage import digest, require, read

PIN = 'fb15a4e8f0e41a525a44fc05382099556440c116df9cf00cb472609655afadc9'
TRIAL = 'material46-1-a2pr_three_words_v1'


SITE = 'site46-1-x2p_composed_adjacent_v2'
SITE_PIN = '90d82ba89bd11c364b7823c9fa9c7a80b4c59027704afc5f8a18c8787480f270'


def replay(doc,slot,item,seen):
    trial = slot['trial']
    site = trial==SITE
    schema = 'site-stop-1' if site else 'field-observation-stop-1'
    count = 5 if site else 3
    meta = doc['task']
    require(doc['schema']==schema and doc['slot']==slot and trial in (TRIAL,SITE)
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
        if site and dest.name=='public-04':
            event = doc['public']
            require(event['source_sha256']==v.sha(src) and event['reward']==0
                    and event['category']=='compile_error' and event['evaluation_role']==role=='public',
                    'Changed first public result')
            return event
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
        if site:
            expected = [(doc['public']['source_sha256'],'public-04','public'),
                        (doc['trace'][-1]['observation']['source_sha256'],'public-06','public')]
            require(doc['trace'][3]['observation_delivered'] and doc['time']['seconds']>0
                    and doc['seconds']==stop['clock'][-1]-stop['clock'][0]
                    and sum(x[2] for x in costs)==doc['meter']['tokens'], 'Changed stop evidence')
        else:
            expected = [(doc['public']['source'],'public-04','public')]
            require(doc['public']['delivered'] is False,'Unexpected visible result')
        require(end==stop['reason']=='public_infrastructure' and not stop['submitted']
                and interrupted==expected and session.trace==doc['trace']
                and session.trace[-1]['observation']['status']=='ENV_ERROR'
                and not session.trace[-1]['observation_delivered'] and next(times,None) is None
                and session.actions==stop['actions']==count+1 and session.tests==stop['tests']==len(expected)
                and len(doc['calls'])==len(costs)==session.request==count,'Changed error boundary')
    return dict(item,trial=trial,model=doc['model'],provider=doc['provider'],reviewed=False,
                interrupted=True,category='public_infrastructure',stop=end,disposition='interrupted',
                source=None,candidate=False,submitted=False,untested=False,reward=None,repair=False,
                grade_seconds=doc['time']['seconds'] if site else None,requests=len(costs),
                seconds=doc['seconds'],first='FAIL' if site else None,actions=count+1,
                tokens=sum(t[2] for t in costs),output=sum(t[1] for t in costs),
                tests=len(expected),edits=len(expected),
                cache=sum(x['response']['usage']['prompt_cache_hit_tokens'] for x in doc['calls']),
                public_gap=False,**{k:slot[k] for k in
                    ('condition','task','limits','origin','initial','spec','verifier','feedback')})


def split(root,group,seen):
    path = root/'interruption.jsonl'
    trial = group[0][1]['trial']
    require(digest(path)==(SITE_PIN if trial==SITE else PIN),'Changed interrupted observation')
    doc, = read(path)
    item,slot = group[0]
    record = replay(doc,slot,item,seen)
    return [*group[1:],(item,dict(slot,trial='supplement-'+trial))],(record,doc)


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


def site_job(root):
    path = root/'interruption.jsonl'
    require(digest(path)==SITE_PIN,'Changed interrupted X2P trial')
    doc, = read(path)
    event = doc['public']
    require(doc['slot']['trial']==SITE and len(doc['compile'])==64 and
            doc['trace'][3]['observation_delivered'] and doc['time']['role']=='public',
            'Unbound compiler receipt')
    return dict(trial=SITE,source=event['source_sha256'],phase='public-04',role='public',
                delivered=True,seconds=doc['time']['seconds'],seal=doc['receipt'],
                category=event['category'],evidence_file=path.name)
