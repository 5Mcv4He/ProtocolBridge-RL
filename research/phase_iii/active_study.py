"""Paired active-pin vs positional input study. Always grade on decoded words."""
from collections import Counter
import json
from . import active_inputs as a, exchange
from .exchange import v, require


def observe(data,c):
    row = exchange.replay(data)
    named = row['arm']=='N'
    start = c.input(False)
    text = a.encode(c,json.loads(start)) if named else start
    require(data['initial']=={'spec.md':a.spec(c) if named else c.spec(),'witness.json':text},
            'Different initial witness')
    answers = list(c.solutions().values())

    def verdict():
        words = a.parse(c,text.encode()) if named else c.parse(text.encode())
        if words is None:
            return None,None
        return tuple(words),int(all(k in xs for k,xs in zip(words,answers,strict=True)))

    seen = set()
    invalid = repeats = 0
    for e in data['trace']:
        if not e['executed']:
            continue
        act,z = e['action'],e['observation']
        if act['tool']=='edit':
            text = act['content']
        elif act['tool']=='test':
            words,value = verdict()
            require(z['status']=={None:'INVALID',1:'PASS',0:'FAIL'}[value],'Public disagreement')
            if value is None:
                invalid += 1
            else:
                repeats += words in seen
                seen.add(words)
    words,value = verdict() if row['submitted'] else (None,None)
    require(row['reward']==value and row['category']==(
            {None:'invalid_submission',0:'insufficient_detection',1:'pass'}[value]
            if row['submitted'] else 'agent_incomplete'),'Terminal disagreement')
    if named and words:
        require(c.parse(json.dumps(words).encode())==list(words),'Decoded file mismatch')
    return dict(row,valid=int(value is not None),success=int(value==1),invalid_tests=invalid,
                repeated_valid=repeats,distinct_tested=len(seen))


def audit(path):
    pool = {c.name:c for c in a.w.catalog()}
    slots = list(a.allocation(pool))
    require(len(slots)==80 and {s['trial'] for s in slots}=={p.stem for p in path.glob('*.json')},
            'Missing pair')
    seen = set()
    for s in slots:
        data = v.read(path/(s['trial']+'.json'))
        require(data['slot']==s,'Unexpected arm')
        for item in data['calls']:
            key = item['response']['id']
            require(key not in seen,'Repeated response')
            seen.add(key)
        yield observe(data,pool[s['task']])


def compare(rows):
    index = {(r['arm'],r['task']):r for r in rows}
    require(len(index)==len(rows)==80 and {r['arm'] for r in rows}=={'A','N'},'Missing arm')
    def metrics(group):
        return {key:round(sum(r[key] for r in group),3) for key in (
            'starts','valid','success','invalid_tests','repeated_valid','distinct_tested','tests',
            'tokens','cache_tokens','requests','grade_seconds','seconds','submitted',
            'submitted_untested','repair_opportunity_chain')}
    result = {}
    groups = {'all':rows}
    for field in ('goal','kind'):
        for val in sorted({r[field] for r in rows}):
            groups[field+'/'+val] = [r for r in rows if r[field]==val]
    for label,group in groups.items():
        by_arm = {k:[r for r in group if r['arm']==k] for k in 'AN'}
        require({r['task'] for r in by_arm['A']}=={r['task'] for r in by_arm['N']},'Unpaired')
        stats = {k:metrics(items) for k,items in by_arm.items()}
        for k in ('success','valid'):
            diffs = Counter()
            net = Counter()
            for r in by_arm['A']:
                delta = index['N',r['task']][k]-r[k]
                diffs[delta] += 1
                net[r['origin']] += delta
            stats[k] = dict(paired=diffs,without_one_parent=[sum(net.values())-v for v in net.values()])
        result[label] = stats
    return result


if __name__=='__main__':
    print(json.dumps(compare(list(audit(a.w.receiver.ROOT/'active-study'))),indent=2))
