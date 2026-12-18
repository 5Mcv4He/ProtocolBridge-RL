"""Assess error sets at input level, before and after actual delivery."""
from collections import Counter
import json
from . import logic_pair as pair, exchange
from .exchange import require,v


def wrong(c,arm,text):
    raw = text.encode()
    if arm=='N':
        if not pair.named.translate(c,raw):
            return None
        return pair.named.independent(c,raw)
    require(arm=='S','Unknown grammar')
    return pair.sv.errors(c,pair.sv.tree(c,raw))


def observe(d):
    row = exchange.replay(d)
    c = pair.cells.generate.Cell(row['kind'])
    arm = row['arm']
    name = 'decision.sv' if arm=='S' else 'decision.json'
    require(d['initial']==pair.inputs(c,row['origin'],arm) and d['task']['deliverable']==name,
            'Wrong initial code')
    text = d['initial'][name]
    before = wrong(c,arm,text)
    require(before,'Vacuous error')
    invalid = 0
    for step in d['trace']:
        if not step['executed']:
            continue
        action,z = step['action'],step['observation']
        if action['tool']=='edit':
            text = action['content']
        elif action['tool']=='test':
            diff = wrong(c,arm,text)
            status = 'INVALID' if diff is None else 'FAIL' if diff else 'PASS'
            require(z['status']==status,'Different decision')
            if diff is None:
                invalid += 1
            else:
                checked = int(min(diff),2)+1 if diff else 2**len(c.pins)
                receipt = d['public'][f"public-{step['action_index']:02d}"]
                require(receipt['checked']==checked,'Wrong first discrepancy')
    final = wrong(c,arm,text) if row['submitted'] else None
    require(row['reward']==(None if final is None else int(not final)),'Unconfirmed reward')
    if final is not None:
        count = 2**len(c.pins)
        require(d['terminal']['checked']==count-(int(max(final),2) if final else 0),
                'Incomplete terminal traversal')
    return dict(row,success=int(row['reward']==1),valid=int(final is not None),invalid_tests=invalid,
                introduced=None if final is None else len(final-before),
                corrected=None if final is None else len(before-final),
                missed=None if final is None else len(before&final),initial_errors=len(before))


def audit(path):
    slots = list(pair.allocation())
    require(len(slots)==72 and {r['trial'] for r in slots}=={p.stem for p in path.glob('*.json')},
            'Missing pair')
    seen = set()
    for s in slots:
        d = v.read(path/(s['trial']+'.json'))
        require(d['slot']==s,'Wrong block')
        for call in d['calls']:
            key = call['response']['id']
            require(key not in seen,'Reused model response')
            seen.add(key)
        yield observe(d)


def compare(rows):
    result = {}
    pairs = {}
    for arm in 'NS':
        group = [r for r in rows if r['arm']==arm]
        pairs[arm] = {(r['kind'],r['origin'],r['block']):r for r in group}
        require(len(group)==len(pairs[arm])==36,'Unpaired')
        result[arm] = {k:round(sum(r[k] for r in group),3) for k in (
            'starts','valid','success','invalid_tests','requests','submitted','submitted_untested',
            'tokens','cache_tokens','seconds','grade_seconds','tests','repair_opportunity_chain')}
        result[arm]['by_block'] = [sum(r['success'] for r in group if r['block']==b) for b in (0,1)]
        result[arm]['broke_other_inputs'] = sum(bool(r['introduced']) for r in group)
    net = Counter()
    for field in ('kind','origin'):
        by = Counter()
        for key,a in pairs['N'].items():
            b = pairs['S'][key]
            require(a['initial_errors']==b['initial_errors'],'Unmatched fault severity')
            delta = b['success']-a['success']
            by[a[field]] += delta
            if field=='kind':
                net[delta] += 1
        result[field] = by
    result['paired_change'] = net
    return result


if __name__=='__main__':
    print(json.dumps(compare(list(audit(pair.receiver.ROOT/'logic-study'))),indent=2))
