"""Measure what happens to a previously effective row under actual editing."""
from collections import defaultdict
import json
from . import partial as pt, exchange
from .exchange import v, require


def observe(data,seed):
    row = exchange.replay(data)
    c = seed.case
    text = seed.start(row['arm'].startswith('R'))
    require(data['initial']=={'spec.md':c.spec(),'witness.json':text},'Different initial test')
    offered = invalid = 0
    ix = seed.effective
    before = c.parse(seed.text.encode())[ix]
    lost_once = False
    for step in data['trace']:
        if not step['executed']:
            continue
        a,z = step['action'],step['observation']
        if a['tool']=='edit':
            text = a['content']
        elif a['tool']=='test':
            good = pt.outcomes(c,text)
            status = 'INVALID' if good is None else 'PASS' if all(good) else 'FAIL'
            require(z['status']==status,'Wrong public judgment')
            invalid += good is None
            lost_once |= bool(good and not good[ix])
            if 'first_unmet_row' in z and step['observation_delivered']:
                offered += 1
    final = pt.outcomes(c,text) if row['submitted'] else None
    require(row['reward']==(None if final is None else int(all(final))),'Unverified final')
    reset_invalid = forced_success = False
    if row['submitted'] and final is None:
        reset_invalid = pt.pin_report.report(c,text.encode(),False)['rule']=='reset must be 0'
        if reset_invalid:
            fixed = [w[:3]+'0'+w[4:] for w in json.loads(text)]
            counterfactual = pt.outcomes(c,json.dumps(fixed))
            forced_success = bool(counterfactual and all(counterfactual))
    return dict(row,reset_invalid=reset_invalid,forced_success=forced_success,
                original_direction=ix,valid=int(final is not None),row_views=offered,
                invalid_tests=invalid,lost_on_legal_test=lost_once,
                success=int(row['reward']==1),
                effective=int(bool(final and final[ix])),
                same_word=int(bool(final and c.parse(text.encode())[ix]==before)),
                other_effective=int(bool(final and final[1-ix])))


def audit(folder):
    seeds = pt.parents()
    slots = list(pt.allocation(seeds))
    require(len(seeds)==11 and {s['trial'] for s in slots}=={p.stem for p in folder.glob('*.json')},
            'Incomplete block')
    seen = set()
    for slot in slots:
        data = v.read(folder/(slot['trial']+'.json'))
        require(data['slot']==slot,'Wrong assignment')
        for call in data['calls']:
            key = call['response']['id']
            require(key not in seen,'Repeated call')
            seen.add(key)
        yield observe(data,seeds[slot['task']])


def compare(rows):
    blocks = defaultdict(dict)
    for row in rows:
        blocks[row['task'],row['block']][row['arm']] = row
    require(len(blocks)==22 and len(rows)==88 and
            all(set(g)=={'Z','R','Z+','R+'} for g in blocks.values()), 'Unmatched comparison')
    changes = {}
    for a,b in (('Z','R'),('Z+','R+'),('Z','Z+'),('R','R+')):
        delta = {k:sum(blocks[k,i][b]['success']-blocks[k,i][a]['success'] for i in range(2))
                 for k,i in blocks if i==0}
        changes[a+' to '+b] = dict(by_parent=delta,net=sum(delta.values()))
    return changes


def report(rows):
    result = {}
    for a in ('Z','R','Z+','R+'):
        group = [r for r in rows if r['arm']==a]
        result[a] = {k:round(sum(r[k] for r in group),3) for k in (
            'starts','success','reset_invalid','forced_success','submitted','valid','effective','same_word','other_effective',
            'tests','invalid_tests','row_views','requests','tokens','cache_tokens','seconds',
            'grade_seconds','repair_opportunity_chain')}
        result[a]['by_block'] = [sum(r['success'] for r in group if r['block']==i)
                                 for i in (0,1)]
    return dict(arms=result,paired=compare(rows))


if __name__=='__main__':
    print(json.dumps(report(list(audit(pt.w.receiver.ROOT/'partial-study'))),indent=2))
