"""A six-start test allowance experiment. Budget debits include a pre-dispatch stop."""
import json
from . import design, exchange, stopped
from .exchange import v, require
from .receiver import ROOT


def verify(data,slot):
    require(data['slot']==slot and data['task']['public_tests']==2
            and data['task']['task_id']==slot['task'],'Changed base or treatment')
    if data['schema']=='public-stop-1':
        row = stopped.replay(data)
        require(slot==design.allocation()[5],'Different exception')
    else:
        row = exchange.replay(data)
        row.update(dispatched=row['tests'],interrupted=False)
    require(len(data['public'])==row['dispatched']<=row['tests']<=slot['limits']['tests'],
            'Unaccounted checks')
    total = 0
    for call in data['calls']:
        response = call['response']
        prompt,_,_ = v.api.metering(response)
        hit = response['usage']['prompt_cache_hit_tokens']
        require(type(hit) is int and 0<=hit<=prompt,'Invalid cache usage')
        total += hit
    if row['reward']==1:
        require(data['terminal']['verification_complete'] and row['category']=='pass',
                'Incomplete success')
    if row['reward'] in (0,1):
        require(row['submitted'] and len(data['terminal']['evidence_sha256'])==64,
                'Missing terminal evidence')
    return dict(row,cache_tokens=total)


def audit(folder=ROOT/'generated'):
    slots = design.allocation()
    require({s['trial'] for s in slots}=={p.stem for p in folder.glob('*.json')},'Missing run')
    seen = set()
    for slot in slots:
        data = v.read(folder/(slot['trial']+'.json'))
        for call in data['calls']:
            key = call['response']['id']
            require(key not in seen,'Reused response')
            seen.add(key)
        yield verify(data,slot)


def summary(rows):
    complete = [r for r in rows if not r['interrupted']]
    stats = {k:round(sum(r[k] for r in rows),3) for k in
             ('starts','submitted','tests','dispatched','requests','interrupted','tokens',
              'cache_tokens','seconds','grade_seconds')}
    stats.update({k:sum(r[k] for r in complete) for k in
                  ('submitted_untested','denied_tests','exhausted','after_cap_changes',
                   'repair_opportunity_chain','regression_observed')})
    return dict(stats,success=sum(r['reward']==1 for r in rows),
                failure=sum(r['reward']==0 for r in rows),
                null=sum(r['reward'] is None for r in rows))


def compare(rows):
    grouped = {}
    for r in rows:
        grouped.setdefault(r['condition'],{})[r['limits']['tests']] = r
    require(len(rows)==18 and len(grouped)==6 and all(set(x)=={2,4,6} for x in grouped.values()),
            'Missing matched arms')
    contrasts = {}
    for a,b in ((2,4),(2,6),(4,6)):
        pairs = [(r[a],r[b]) for r in grouped.values()]
        judged = [(x['reward'],y['reward']) for x,y in pairs if None not in (x['reward'],y['reward'])]
        submitted = [(x,y) for x,y in pairs if x['submitted'] and y['submitted']]
        contrasts[f'{a}-{b}'] = dict(binary=len(judged),improved=sum(x<y for x,y in judged),
            worse=sum(x>y for x,y in judged),both_submitted=len(submitted),
            untested_change=sum(y['submitted_untested']-x['submitted_untested'] for x,y in submitted))
    return dict(groups={k:summary([r for r in rows if r['limits']['tests']==k]) for k in (2,4,6)},
                paired=contrasts)


if __name__=='__main__':
    print(json.dumps(compare(list(audit())),indent=2))
