"""Reconcile the Phase III open profiles with later measurements without changing IDs."""
from collections import defaultdict
from functools import lru_cache

from research.phase_iii import assignment_guard, suite
from .coverage import digest, require

FAMILIES = ('sampled_receiver','sampled_service','lin_service')
FIELDS = ('task','spec','file','initial','verifier','feedback','limits','runtime')


def signature(r):
    return suite.v.api.digest([r[k] for k in FIELDS])


def frame(history, standard):
    """Count exposure, not exchangeability across service dates or grammar amendments."""
    groups = defaultdict(list)
    exposures = defaultdict(list)
    eligible = [x for x in history if x['phase']=='III' and x['status']=='open-study']
    require(len(eligible)==1515 and len({r['config'] for r in eligible})==976,'Profile drift')
    for r in eligible:
        groups[signature(r)].append(r)
    require(len(groups)==976 and all(len({x['config'] for x in g})==1 for g in groups.values()),
            'Changed crosswalk')
    for r in [*history,*standard]:
        if r['phase'] not in ('IV.5','IV.6') or r['family'] not in FAMILIES:
            continue
        key = signature(r)
        require(key in groups and r.get('study_role') not in ('reserved','continuation')
                and r['family']==groups[key][0]['family'], 'No comparable early entry')
        exposures[key].append(r)
    require(sum(map(len,exposures.values()))==318,'Missing overlap')
    seen = set()
    for key,group in sorted(groups.items()):
        anchor = min(group,key=lambda r:r['trial'])
        prior = group+exposures[key]
        ids = {r['trial'] for r in prior}
        require(len(ids)==len(prior) and not seen & ids and
                all(r['reviewed'] and r['model']=='deepseek-flash' and
                    r['provider']=='deepseek' for r in prior),'Unreviewed or repeated record')
        seen.update(ids)
        yield dict(config=anchor['config'],signature=key,parent=anchor['trial'],
                   profile=anchor['cohort'],family=anchor['family'],activity=anchor['activity'],
                   runtime=anchor['runtime'],file=anchor['file'],history=len(group),later=len(prior)-len(group),
                   earlier_trials=sorted(ids),needed=max(0,3-len(prior)),
                   forecast=round(sum(x['tokens'] for x in prior)/len(prior)))


@lru_cache(None)
def inventory(profile):
    return suite.inventory(profile)


def original(item):
    s = inventory(item['profile'])[item['parent']]
    require(s.get('executor','direct')==item['runtime'] and
            signature(dict(s,file=item['file'],runtime=item['runtime']))==item['signature'],
            'Crosswalk does not match inputs')
    return s


def bind(item,dest,prefix):
    s = original(item)
    dest.mkdir()
    meta,files,g,replay = suite._make(item['profile'],s,dest,prefix)
    require(meta['task_id']==s['task'] and meta['deliverable']==item['file']
            and set(files)=={'spec.md',item['file']} and digest(files['spec.md'])==s['spec']
            and digest(files[item['file']])==s['initial'], 'Changed public artifact')
    if not isinstance(g,assignment_guard.Guard):
        meta,files,g,replay = assignment_guard.protect(meta,files,g,replay)
    require(isinstance(g,assignment_guard.Guard)==(item['file'] in assignment_guard.NAMES),
            'Assignment policy missing')
    return meta,files,g,replay


def schedule(items):
    rounds = [defaultdict(list),defaultdict(list)]
    for x in items:
        if not x['needed']:
            continue
        s = original(x)
        for i in range(3-x['needed'],3):
            slot = dict(s,trial=f"origins46-{i}-{x['signature'][:20]}")
            bucket = (x['profile'],x['runtime'])
            rounds[i-1][bucket].append((x,slot))
    require([sum(map(len,g.values())) for g in rounds]==[466,822], 'Recompute issuance')
    for wave,g in enumerate(rounds,1):
        order = sorted(g,reverse=wave==2)
        slots = []
        while any(g.values()):
            for k in order:
                if g[k]:
                    slots.append(g[k].pop())
        if wave==1:
            yield 'origins46-pilot',slots[:len(order)]
            slots = slots[len(order):]
        for i in range(0,len(slots),40):
            yield f'origins46-w{wave}-{i//40:02}',slots[i:i+40]


def cells(pairs):
    return [({k:item[k] for k in ('file','runtime','config','family','activity')},s)
            for item,s in pairs]
