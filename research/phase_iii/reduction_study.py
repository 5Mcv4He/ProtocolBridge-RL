"""Recompute the 2x2 starting-history and test-allowance study from public receipts."""
from collections import Counter
import json

from . import reduction as red, exchange
from .exchange import v,require


def grade(c,language,text,receipt):
    seq = c.parse(text.encode())
    if not seq:
        require(receipt['reward'] is None and not receipt['verification_complete'],'Invalid accepted')
        return 'invalid'
    value,distinct = red.wave_review.evidence(c,seq)
    cause = 'pass' if tuple(seq) in language else 'collision' if distinct<3 else 'long'
    require(receipt['evidence_sha256']==value and receipt['checked']==len(seq)
            and receipt['verification_complete'] and receipt['reward']==int(cause=='pass')
            and c.objective(seq)==cause,'Unexpected result')
    return cause


def observe(data,parent):
    r = exchange.replay(data)
    c = red.wave.inventory()[r['task']]
    repair = r['arm'][0]=='R'
    text = parent['text'] if repair else c.start()
    require(data['initial']=={'spec.md':c.spec(),'events.json':text},'Initial version changed')
    outcomes = []
    for step in data['trace']:
        if not step['executed']:
            continue
        a,z = step['action'],step['observation']
        if a['tool']=='edit':
            text = a['content']
        if a['tool']=='test':
            receipt = data['public'][f"public-{step['action_index']:02d}"]
            result = grade(c,parent['language'],text,receipt)
            require(z['status']=={'pass':'PASS','invalid':'INVALID','long':'FAIL',
                                 'collision':'FAIL'}[result],'Unexpected public test')
            outcomes.append(result)
    final = grade(c,parent['language'],text,data['terminal']) if r['submitted'] else 'unsubmitted'
    return dict(r,outcome=final,success=int(final=='pass'),separates=int(final in ('long','pass')),
                ever_long='long' in outcomes,used_extra=len(outcomes)>4,
                can_delete=bool(parent['reducible']),minimum=len(parent['language'][0]),
                original_submission=not parent['action'],lost=int(final=='collision' and (
                    repair or 'long' in outcomes)))


def audit(folder):
    slots = list(red.allocation())
    require(len(slots)==80 and {s['trial'] for s in slots}=={p.stem for p in folder.glob('*.json')},
            'Wrong matrix')
    seen = set()
    for s in slots:
        d = v.read(folder/(s['trial']+'.json'))
        require(d['slot']==s,'Treatment drift')
        for call in d['calls']:
            key = call['response']['id']
            require(key not in seen,'Repeated call')
            seen.add(key)
        yield observe(d,red.seeds()[s['task']])


def report(rows):
    result = {}
    grid = {}
    for arm in ('Z4','Z8','R4','R8'):
        group = [r for r in rows if r['arm']==arm]
        grid[arm] = {r['task']:r for r in group}
        require(len(grid[arm])==len(group)==20,'Missing data')
        stats = {k:round(sum(r[k] for r in group),3) for k in (
            'starts','requests','tokens','cache_tokens','seconds','grade_seconds','tests',
            'success','separates','submitted','submitted_untested','repair_opportunity_chain',
            'used_extra','lost','ever_long')}
        result[arm] = dict(stats,outcomes=Counter(r['outcome'] for r in group),
                           among_deletable=Counter(r['outcome'] for r in group if r['can_delete']),
                           solved_kind=Counter(r['kind'] for r in group if r['success']))
    for a,b in (('Z4','Z8'),('R4','R8'),('Z4','R4'),('Z8','R8')):
        result[a+' to '+b] = {field:Counter(grid[b][k][field]-item[field] for k,item in grid[a].items())
                             for field in ('success','separates')}
    return result


if __name__=='__main__':
    print(json.dumps(report(list(audit(red.wave.ROOT/'reduce-study'))),indent=2))
