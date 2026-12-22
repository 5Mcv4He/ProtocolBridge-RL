"""A dispatched test can fail without returning a receipt or a duration."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from research.phase_ii.audit import require,fingerprint
from research.phase_iii import exchange,reader
from research.phase_iv6 import baseline,stability
from research.phase_iv6.coverage import read,digest
from .channels import v

SCHEMA = 'public-dispatch-stop-1'


def replay(doc,slot,seen):
    require(doc['schema']==SCHEMA and doc['slot']==slot and slot['feedback']=='category'
            and doc['provider']=='deepseek' and doc['model']=='deepseek-flash'
            and doc['task']==dict(task_id=slot['task'],deliverable='target.sv')
            and set(doc['initial'])=={'spec.md','target.sv'} and
            fingerprint(doc['initial']['spec.md'])==slot['spec'] and
            fingerprint(doc['initial']['target.sv'])==slot['initial'],'Unbound stop')
    stop = doc['stop']
    final = doc['interruption']
    used = set()
    calls = []
    def grade(src,dest,role):
        key = dest.name
        require(role=='public' and key not in used,'Wrong grade')
        if key==f"public-{stop['actions']:02d}":
            require(final==dict(stage='dispatch_without_receipt',action=stop['actions'],
                                source=digest(src)),'Changed failing source')
            raise ValueError('Replay recorded dispatch interruption')
        r = doc['public'][key]
        require(digest(src)==r['source_sha256'] and r['evaluation_role']=='public','Stale result')
        used.add(key)
        return r
    def send(i,request,timeout):
        item = doc['calls'][i-1]
        r = item['response']
        require(i==len(calls)+1 and v.api.digest(request)==item['request'] and
                r['id'] not in seen and r['model']==doc['model'],'Repeated or changed response')
        seen.add(r['id'])
        calls.append(r)
        return r
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {}
        for k,text in doc['initial'].items():
            files[k] = root/k
            files[k].write_bytes(text.encode())
        s = v.start(root,doc['task'],files,grade,v.Limits(**slot['limits']))
        exchange.attach(s,slot)
        times = iter(stop['clock'])
        why = v.solve(s,send,lambda:next(times))
        require(why==stop['reason']=='public_infrastructure' and not stop['submitted'] and
                not s.submitted and 'submission' not in doc and stop['clock']==sorted(stop['clock'])
                and next(times,None) is None and stop['tests']==s.tests==len(used)+1 and
                s.trace==doc['trace'] and len(s.trace)==stop['actions']==s.actions and
                s.trace[-1]['observation']['status']=='ENV_ERROR' and
                s.trace[-1]['observation']['source_sha256']==final['source'] and
                len(calls)==len(doc['calls'])==s.request and used==set(doc['public'])==set(doc['times'])
                and all(t['role']=='public' and t['seconds']>0 for t in doc['times'].values()),
                'Unexplained dispatch failure')
    n = sum(v.api.metering(msg)[2] for msg in calls)
    require(doc['terminal']==dict(category='agent_incomplete',reward=None) and
            doc['audit']==dict(starts=1,requests=len(calls),actions=stop['actions'],tests=stop['tests'],
                               submitted=False,source=None,stop=why,reward=None,category='agent_incomplete',
                               tokens=n,server_models=[doc['model']]),'Accounting mismatch')
    # The older signals calculator only needs to know that one test lacks a receipt.
    signals = reader.signals(dict(doc,schema='public-stop-1'))
    first = next(e['observation']['status'] for e in doc['trace']
                 if e['executed'] and e['action']['tool']=='test')
    return dict(signals,trial=slot['trial'],condition=slot['condition'],task=slot['task'],
                tokens=n,output=sum(r['usage']['completion_tokens'] for r in calls),
                cache=sum(r['usage']['prompt_cache_hit_tokens'] for r in calls),requests=len(calls),
                submitted=False,source=None,reward=None,category='agent_incomplete',stop=why,
                repair=False,reviewed=False,candidate=False,interrupted=True,untested=False,
                first=first,public_gap=False,seconds=doc['seconds'],
                grade_seconds=sum(x['seconds'] for x in doc['times'].values()),limits=slot['limits'])


def measure(item,slot,doc,seen):
    from . import transport_stop
    if doc['schema']==transport_stop.SCHEMA:
        r = transport_stop.replay(doc,slot,seen)
    elif doc['schema']==SCHEMA:
        r = replay(doc,slot,seen)
    else:
        return baseline.measure(doc,item,slot,seen)
    require(item['file']=='target.sv' and item['runtime']=='direct','Wrong activity')
    return dict(r,model=doc['model'],provider=doc['provider'],config=item['config'],
                family=item['family'],file=item['file'],runtime=item['runtime'],activity=item['activity'],
                actions=len(doc['trace']),tests=doc['audit']['tests'],**{k:slot[k] for k in
                ('origin','initial','spec','verifier','feedback')})


def verify_batch(folder,ref,pairs,seen):
    root = folder/ref['batch']
    seal = v.read(root/'seal.json')
    require(digest(root/'seal.json')==ref['seal'] and
            digest(root/'records.jsonl')==seal['evidence'],'Changed batch')
    docs = list(read(root/'records.jsonl'))
    rows = [measure(i,s,d,seen) for (i,s),d in zip(pairs,docs,strict=True)]
    calls = [q for d in docs for q in d['calls']]
    counts = seal['counts']
    r = dict(stability.rates(rows),output=sum(t['output'] for t in rows),cache=sum(t['cache'] for t in rows))
    full = 2*r['tokens']+6*r['output']
    dates = [q['response']['created'] for q in calls]
    require(len(rows)==counts['launches'] and len(calls)==counts['requests'] and
            abs(sum(q['seconds'] for q in calls)-counts['request_s'])<1e-4 and
            r['submitted']==counts['submitted'] and r['tokens']==counts['tokens'] and
            abs(r['grading_seconds']-counts['grade_s'])<1e-4 and
            Counter(str(t['reward']) for t in rows)==counts['rewards'] and
            full==counts['undiscounted_micro_cny'] and
            round((25*full-49*r['cache'])/25)==counts['peak_estimate_micro_cny'],'Incomplete ledger')
    return rows,dict(counts,cache=r['cache'],output=r['output'],server_epoch=[min(dates),max(dates)])
