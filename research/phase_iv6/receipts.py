"""Replay the original public runtime with each new receipt. No calls to providers."""
from functools import lru_cache
import json
from pathlib import Path

from research.phase_iii import reader
from research.phase_iv import budget, delivery, scorecard
from .coverage import ROOT, catalog, digest, order, read, require
from .stability import rates
from .review import evidence


@lru_cache(None)
def original():
    require(digest(ROOT/'original.jsonl')==json.loads((ROOT/'intake.json').read_text())['files']['original'],
            'Original coverage list changed')
    return list(order(list(read(ROOT/'original.jsonl'))))


def verify(doc,planned,cells,seen):
    slot = doc['slot']
    target = cells[planned['config']]
    profile = planned['profile']
    require(slot==dict(target['slot'],trial=planned['trial']) and profile==target['profile'],
            'Changed starting condition')
    require(delivery.configuration(slot,doc['task']['deliverable'])==planned['config'],
            'Changed delivery identity')
    if doc['schema'] in ('storage-stop-1','truncated-scope-1','timeout-scope-1'):
        from .interruption import entry
        return scorecard.trial(entry(doc,planned,seen),doc)
    reader.check(doc,seen)
    with evidence(doc):
        row = scorecard.trial(dict(budget.entry(profile,doc),config=planned['config']),doc)
    return row


def recovery_order(jobs, interrupted):
    """Only a verified incomplete interaction creates a new position, once."""
    names = set(interrupted)
    require(names <= {j['trial'] for j in jobs}, 'Unknown interruption')
    return [dict(j,trial='supplement-'+j['trial'],incident=j['trial'])
            for j in jobs if j['trial'] in names]


def replay(folder,seal,seen,cells,offset,supplements=()):
    require(digest(folder/'manifest.json')==seal, 'Manifest changed')
    receipt = json.loads((folder/'manifest.json').read_text())
    require(receipt['coverage']==digest(ROOT/'intake.json') and
            all(digest(folder/(k+'.jsonl'))==receipt[k] for k in ('results','sessions')), 'Evidence changed')
    n = receipt['counts']['launches']
    plan = original() if offset<len(original()) else [*original(),*supplements]
    require(0<=offset<offset+n<=len(plan) and folder.name==f'core-{offset:04}-{offset+n:04}',
            'Unexpected enrollment')
    rows = []
    before = len(seen)
    for job,doc,row in zip(plan[offset:offset+n],read(folder/'sessions.jsonl'),
                           read(folder/'results.jsonl'),strict=True):
        require(verify(doc,job,cells,seen)==row,'Published record differs from replay')
        rows.append(row)
    counts = receipt['counts']
    metrics = rates(rows)
    require(len(seen)-before==metrics['requests']==counts['requests'] and
            all(counts[k]==metrics[k] for k in ('submitted','tokens')) and
            abs(counts['grade_s']-metrics['grading_seconds'])<1e-4 and
            counts['rewards']=={k:v for k,v in [('0',metrics['failed']),('1',metrics['success']),
                                               ('None',metrics['null'])] if v}, 'Denominator drift')
    return rows


def load(root,index,pin):
    """Use an external trusted digest for the list, never one supplied by a session."""
    require(digest(index)==pin,'Changed batch list')
    cells = catalog()
    seen = set()
    offset = 0
    interrupted = set()
    for item in read(index):
        name = item['batch']
        require(Path(name).name==name and name.startswith('core-'),'Invalid batch path')
        extras = recovery_order(original(),interrupted) if offset>=len(original()) else ()
        rows = replay(root/name,item['seal'],seen,cells,offset,extras)
        for row in rows:
            if not row['reviewed']:
                require(row['interrupted'] and row['reward'] is None and
                        (row['category'] in ('infrastructure_storage','simulation_inconclusive') or row.get('stop')=='truncated_call'),
                        'Uninvestigated interruption')
                if offset<len(original()):
                    interrupted.add(row['trial'])
        offset += len(rows)
        yield from rows


def inspect(root,index,pin):
    """Portable execution and cost audit. Project timing separately from request cost."""
    rows = list(load(root,index,pin))
    counts = rates(rows)
    observations = []
    dates = []
    for item in read(index):
        folder = root/item['batch']
        meta = json.loads((folder/'manifest.json').read_text())
        batch = meta['counts']
        sessions = list(read(folder/'sessions.jsonl'))
        calls = [q for doc in sessions for q in doc['calls']]
        usage = [q['response']['usage'] for q in calls]
        prompt,out,hit = [sum(u[key] for u in usage) for key in
                          ('prompt_tokens','completion_tokens','prompt_cache_hit_tokens')]
        require(all(u['total_tokens']==u['prompt_tokens']+u['completion_tokens']
                    and 0<=u['prompt_cache_hit_tokens']<=u['prompt_tokens'] for u in usage),
                'Inconsistent token receipt')
        full = 2*prompt+8*out
        require(batch['tokens']==prompt+out and batch['undiscounted_micro_cny']==full and
                batch['peak_estimate_micro_cny']==round((25*full-49*hit)/25) and
                abs(batch['request_s']-sum(q['seconds'] for q in calls))<1e-4 and
                meta['UTC_end']-meta['UTC_start']==batch['elapsed']>=0,
                'Cost or clock mismatch')
        dates.extend(q['response']['created'] for q in calls)
        observations.append(dict(batch,prompt=prompt,output=out,hit=hit))
    costs = {k:sum(x[k] for x in observations) for k in
             ('prompt','output','hit','elapsed','grade_s','request_s','peak_estimate_micro_cny',
              'undiscounted_micro_cny')}
    require(counts['tokens']==costs['prompt']+costs['output'],'Global token discrepancy')
    return dict(counts=counts,costs=costs,server_epoch=[min(dates),max(dates)])
