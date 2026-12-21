"""Verify a prefix of the cross-stage runs. Quick is always a subset of Standard."""
import argparse
from collections import Counter
from pathlib import Path
import json

from research.phase_iii import exchange
from research.phase_iv import bench, delivery, episode
from research.phase_iv5 import consumer
from . import comparison, edges, panel, stability, uart
from .coverage import digest, freeze, read, require


def enrollment():
    for item, slot in panel.schedule(panel.roster()):
        yield 'std',item,slot
    for group, catalog, stem in [('uart',uart.catalog,'frames'),('edges',edges.catalog,'edges')]:
        tasks = list(catalog())
        for repeat in range(1,4):
            for i,(s,_,_,p) in enumerate(tasks,1):
                slot = dict(s,trial=f'{stem}-{repeat}-{i:02}')
                item = dict(file='target.sv',config=delivery.configuration(s,'target.sv'),
                            family=s['kind'],activity=s['origin'],key=s['condition'],runtime='direct')
                yield group,item,slot


def windows(items):
    for i in range(1,6):
        for role in ('std','uart','edges'):
            cells = [(item,s) for tag,item,s in items if tag==role and int(s['trial'].split('-')[1])==i]
            if not cells:
                continue
            if i==1:
                early = [c for c in cells if (c[0]['quick'] if role=='std' else c[1]['origin']=='design')]
                yield 'wave6-'+role+'-pilot',early
                cells = [pair for pair in cells if pair not in early]
            yield f'wave6-{role}-{i}',cells


def measure(doc, item, slot, seen):
    require(slot==doc['slot'] and item['file']==doc['task']['deliverable'] and
            slot.get('executor','direct')==item['runtime'] and
            item['runtime'] in ('sdk','direct'),'Mismatched entry')
    if item['runtime']=='sdk' or 'meter' in doc:
        from research.phase_iii.executor_study import checked
        require('meter' in doc and slot.get('executor')==item['runtime'],'Missing dispatch log')
        checked(doc,doc['meter'])
    runtime = bench if item.get('profile')=='burst-scope' else exchange
    if 'runner' in item:
        runtime = {'observe':exchange,'episode':episode,'bench':bench}[item['runner']]
    audit = runtime.replay(doc)
    r = consumer.measure(doc,seen)
    require(all(audit[k]==r[k] for k in ('reward','category','submitted','source','requests','tokens')),
            'Runtime differs from independent reader')
    row = dict(r,model=doc['model'],provider=doc['provider'],config=item['config'],
               family=item['family'],file=item['file'],runtime=item['runtime'],activity=item['activity'],
               actions=len(doc['trace']),tests=audit['tests'],**{k:slot[k] for k in
               ('origin','initial','spec','verifier','feedback')})
    if 'profile' in item:
        require(comparison.compatible(item,row),'Incorrect panel condition')
    return row


def verify_batch(root, entry, cells, seen):
    path = root/entry['batch']
    require(digest(path/'seal.json')==entry['seal'],'Changed receipts')
    seal = json.loads((path/'seal.json').read_text())
    require(digest(path/'records.jsonl')==seal['evidence'],'Changed sessions')
    counts = seal['counts']
    before = len(seen)
    rows,dates = [],[]
    request_seconds = 0
    for (item,slot),doc in zip(cells,read(path/'records.jsonl'),strict=True):
        rows.append(measure(doc,item,slot,seen))
        for q in doc['calls']:
            dates.append(q['response']['created'])
            request_seconds += q['seconds']
    metrics = stability.rates(rows)
    tokens = metrics['tokens']
    output, cache = (sum(r[k] for r in rows) for k in ('output','cache'))
    full = 2*(tokens-output)+8*output
    require(counts['launches']==len(cells) and len(seen)-before==metrics['requests']==counts['requests']
            and counts['submitted']==metrics['submitted'] and counts['tokens']==tokens and
            counts['rewards']==Counter(str(r['reward']) for r in rows) and
            abs(request_seconds-counts['request_s'])<1e-4 and
            abs(metrics['grading_seconds']-counts['grade_s'])<1e-4 and
            counts['undiscounted_micro_cny']==full and
            counts['peak_estimate_micro_cny']==round((25*full-49*cache)/25),'Batch reconciliation')
    return rows,dict(counts,cache=cache,output=output,server_epoch=[min(dates),max(dates)])


def collect(root,index,pin,seen=None):
    require(digest(index)==pin,'Changed window order')
    phases = list(windows(list(enrollment())))
    schedule = list(read(index))
    require(0<len(schedule)<=len(phases),'Empty or oversized run')
    if seen is None:
        seen = set()
    for entry,(name,cells) in zip(schedule,phases):
        require(entry['batch']==name,'Out-of-order or repeated group')
        rows,summary = verify_batch(root,entry,cells,seen)
        yield name,rows,summary


def report(rows):
    enrollment_keys = {item['config'] for item in panel.roster()}
    enrolled = [r for r in rows if r['config'] in enrollment_keys]
    result = dict(total=stability.rates(rows))
    for label,items in [('quick',panel.roster(True)),('standard',panel.roster())]:
        requested = {x['config'] for x in items}
        subset = [r for r in enrolled if r['config'] in requested]
        groups = Counter(r['config'] for r in subset)
        result[label] = dict(cells=len(requested),observed=len(groups),
                             complete=set(groups)==requested and set(groups.values())=={5})
        if set(groups)==requested:
            result[label]['observations'] = comparison.report(items,subset)
    return result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('index',type=Path)
    p.add_argument('sha256')
    p.add_argument('destination',type=Path)
    a = p.parse_args()
    batches = list(collect(a.root,a.index,a.sha256))
    records = [dict(r,window=name) for name,rows,_ in batches for r in rows]
    summary = report(records)
    a.destination.mkdir()
    ledger = freeze(a.destination/'results.jsonl',records)
    freeze(a.destination/'counts.jsonl',[dict(summary,windows={k:t for k,_,t in batches},
                                               ledger=ledger,receipts=a.sha256)])
    print(summary['total'])
