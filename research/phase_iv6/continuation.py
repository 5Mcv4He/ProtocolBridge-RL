"""Close IV.5 repeat deficits outside the original IV bank, without sampling on rewards."""
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from research.phase_iv.delivery import configuration
from research.phase_iv5 import consumer, matched, missing, width
from .coverage import ROOT, read, require
from .intake import registry

TRACKS = ('capacity', 'controller', 'pilot', 'matched-r1', 'missing')


def deficits(history, completed):
    """Only reviewed observation counts are used. Preserve the frozen B membership."""
    rows = [x for x in registry(history, read(ROOT/'original.jsonl')) if x['scope']=='B']
    require(len(rows)==741, 'IV.5 population drift')
    counts = Counter(x.get('config') for x in history if x['phase']=='IV.5' and x['reviewed'])
    ids = {r['trial'] for r in history}
    for r in completed:
        require(r['trial'] not in ids and r['phase']=='IV.6' and r['study_role'] in ('standard','allowance'),
                'Unexpected baseline adjustment')
        ids.add(r['trial'])
        counts[r['config']] += int(r['reviewed'])
    for r in rows:
        n = counts[r['key']]
        yield dict(r, reviewed=n, deficit=0 if r['action']=='isolate' else max(0,3-n))


@lru_cache(None)
def bank():
    current = {s['trial']:s for s in width.allocate('controller',width.STARTS,1,491)}
    result = {}
    for track in TRACKS:
        for original in consumer.schedule(track):
            s = current[original['trial']] if track=='controller' else original
            require(s==original or dict(s,bank=original['bank'])==original, 'Changed controller')
            result[original['trial']] = track,s
    return result


def materialize(item, dest, prefix):
    track,src = bank()[item['parent']]
    builder = {'controller':width,'missing':missing}.get(track,matched)
    m,files,g,replay = builder.materialize(src, dest, prefix)
    require(m['deliverable']==item['file'] and m['task_id']==src['task'] and
            configuration(src,m['deliverable'])==item['config'] and all(
                matched.v.sha(files[k])==src[v] for k,v in [('spec.md','spec'),(item['file'],'initial')]),
            'Incompatible working files')
    return m,files,g,replay


def plan(history, completed):
    prior = {x['trial']:x for x in history}
    pools = defaultdict(list)
    for row in deficits(history, completed):
        if not row['deficit']:
            continue
        parent = next(k for k in row['trials'] if k in bank() and prior[k]['reviewed'])
        track,s = bank()[parent]
        old = prior[parent]
        require(row['action']=='calibrate by family' and row['runtime']=='direct'
                and row['file']=='target.sv' and row['key']==configuration(s,row['file'])
                and all(old[k]==s[k] for k in ('spec','initial','verifier','feedback','limits','task'))
                and old['provider']=='deepseek' and old['model']=='deepseek-flash',
                'Lost IV.5 comparator')
        runner = {'scan-repair':'episode','burst-scope':'bench'}.get(s.get('profile'),'observe')
        item = dict(config=row['key'],family=row['family'],file=row['file'],runtime=row['runtime'],
                    activity=row['activity'],parent=parent,runner=runner,track=track)
        for n in range(row['deficit']):
            slot = dict(s,trial=f"extend46-{n+1}-{row['key'][:20]}")
            pools[n,track,runner].append((item,slot))
    require(sum(map(len,pools.values()))==169 and
            len({i['config'] for group in pools.values() for i,_ in group})==117,
            'Review the frozen deficit before enrolling more runs')
    # Pilot one condition per materialization path and driver. No outcome filtering.
    pilot, pending = [], []
    for (n,track,driver),cells in sorted(pools.items()):
        if not n:
            pilot.append(cells[0])
            cells = cells[1:]
        pending.extend(cells if not n else cells[::-1])
    yield 'extend46-pilot',pilot
    for i in range(0,len(pending),16):
        yield f'extend46-{i//16:02d}',pending[i:i+16]


def append(records, old, seen, root, pin):
    """Consume and validate the prior panels before computing the residual schedule."""
    from . import baseline
    from .coverage import digest
    completed = []
    for pair in records:
        row,_ = pair
        if row['study_role'] in ('standard','allowance'):
            completed.append(row)
        yield pair
    path = root/'index.jsonl'
    require(digest(path)==pin, 'Changed extension receipts')
    for (key,cells),entry in zip(plan(list(old.values()),completed),read(path),strict=True):
        require(key==entry['batch'], 'Changed batch order')
        rows,_ = baseline.verify_batch(root, entry, cells, seen)
        for (item,s),r,doc in zip(cells,rows,read(root/key/'records.jsonl'),strict=True):
            base = old[item['parent']]
            require(r['reviewed'] and not r['public_gap'] and base['study_role']!='reserved',
                    'Review interruption or observation conflict')
            usage = [r['disposition']]+(['retested_repair'] if r['repair'] else [])
            row = dict(r,phase='IV.6',cohort=key,status='followup',arm=s['arm'],
                       study_role='continuation',reference_trial=item['parent'],usage=usage,
                       exclude=[],previous_track=item['track'], **{k:base[k] for k in
                       ('domain','base','role','capability','complexity','engineering_object')})
            link = dict(task=r['task'],keep_together=base['inherited'],file=r['file'])
            full = dict(row,trace=doc['trace'],submission=doc.get('submission'))
            yield row,(link,full,'followup',doc['initial'],{item['parent']})


def report(rows):
    """Scope B only. Count each visible session once, including nulls and interruptions."""
    history = [r for r in rows if r['phase']!='IV.6']
    overlap = [r for r in rows if r['phase']=='IV.6' and r['study_role'] in ('standard','allowance')]
    old, fresh, prior = defaultdict(list),defaultdict(list),defaultdict(list)
    for r in history:
        if r['phase']=='IV.5':
            old[r['config']].append(r)
    for r in overlap:
        prior[r['config']].append(r)
    for r in rows:
        if r.get('study_role')=='continuation':
            fresh[r['config']].append(r)
    for row in deficits(history,overlap):
        key = row['key']
        before = old[key]
        more = fresh.pop(key,[])
        require(len(more)==row['deficit'] and all(x['reviewed'] for x in more),
                'Missing or surplus repeat')
        combined = before+prior[key]+more
        binary = [r for r in combined if r['reward'] is not None]
        yield dict(config=key,task=row['task'],family=row['family'],activity=row['activity'],
                   isolated=row['action']=='isolate', historical=len(before),overlap=len(prior[key]),
                   appended=len(more),starts=len(combined), reviewed=row['reviewed']+len(more),
                   binary=len(binary),success=sum(r['reward']==1 for r in binary),
                   null=len(combined)-len(binary),trials=sorted(x['trial'] for x in combined))
    require(not fresh,'Out-of-scope configuration')
