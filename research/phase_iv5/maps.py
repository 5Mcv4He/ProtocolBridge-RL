"""Separate input search from fault coverage, sequence legality and fault localization."""
from collections import Counter,defaultdict
import json
from . import trim,faults,preservation,effects
from .matched import require,fingerprint


def signature(slot,text,start):
    cone = faults.a.inventory()[slot['task']]
    if faults.decode(cone,'compact',text) is None:
        return None
    missing = preservation.obligations(dict(slot,origin='compact'),text)
    if slot['origin']=='trim' and not trim.subsequence(json.loads(start),json.loads(text)):
        missing.add('ordering')
    return missing


def inspect(doc):
    s = doc['slot']
    original = text = doc['initial']['patterns.json']
    last = signature(s,text,original)
    counts = Counter(starts=1)
    applied = False
    for e in doc['trace']:
        z = e['observation']
        a = e['action']
        if not e['executed']:
            continue
        if a['tool']=='edit' and text!=a['content']:
            text = a['content']
            now = signature(s,text,original)
            if now is None:
                counts['invalid_edits'] += 1
            if last is not None and now is not None:
                counts['compared'] += 1
                counts['lost_pins'] += any(isinstance(x,tuple) for x in now-last)
                counts['tradeoff'] += bool(now-last and last-now)
                counts['lost_coverage_on_shortening'] += ('capacity' in last-now and
                                                        any(isinstance(x,tuple) for x in now-last))
                counts['resolved'] += bool(last and not now)
            last = now
        if a['tool']=='test':
            expected = 'INVALID' if last is None else 'FAIL' if last else 'PASS'
            require(expected==z['status'] and fingerprint(text)==z['source_sha256'],'Wrong test')
            info = trim.fault_map(s,text) if s['policy']=='fault_map' and expected=='FAIL' else None
            require(z.get('public_fault_map')==info,'Unexpected feedback')
            if info is not None and e['observation_delivered']:
                counts['received_maps'] += 1
                applied = True
    counts['exposed'] = int(applied)
    if 'submission' in doc:
        require(doc['submission']==text and doc['terminal']['reward']==(
            None if last is None else int(not last)),'Disputed compaction')
        if last is not None:
            counts['judged'] += 1
            counts['missing_pins'] += any(isinstance(x,tuple) for x in last)
            counts['over_length'] += 'capacity' in last
            counts['order_violation'] += 'ordering' in last
    return counts


def analyze(items):
    modes = defaultdict(list)
    edits = defaultdict(Counter)
    changes = defaultdict(Counter)
    for r,d in items:
        s = d['slot']
        mode,policy = s['origin'],s['policy']
        modes[mode].append((r,d))
        counts = inspect(d)
        edits[mode+'/'+policy].update(counts)
        parent = s['parent_trial']
        if parent:
            n = len(trim.origins()[parent][2])
            key = mode+('/feasible' if n else '/replacement_required')
            changes[key].update(starts=1,success=r['reward']==1)
    require({k:len(v) for k,v in modes.items()}==dict(blank=80,trim=180,rewrite=200),
            'Incomplete contrast')
    return dict(edits=dict(edits),reachability=dict(changes),
                contrasts={k:effects.contrast('trim',v) for k,v in modes.items()})


def observations(items):
    result = Counter()
    for r,d in items:
        s = d['slot']
        events = []
        for e in d['trace']:
            if not e['executed'] or e['action']['tool']!='test':
                continue
            receipt = d['public']['public-%02d'%e['action_index']]
            z = e['observation']
            expected = receipt.get('checked') if s['policy']=='event' else None
            require(receipt['source_sha256']==z['source_sha256'] and
                    z.get('page_observation')==expected,'Wrong diagnostic')
            if expected and e['observation_delivered']:
                events.append(expected)
        result['received'] += bool(events)
        result['received_and_success'] += bool(events) and r['reward']==1
    return dict(exposures=result,contrast=effects.contrast('sweep',items))
