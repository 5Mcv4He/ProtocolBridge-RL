"""Rebuild three-arm studies without using any held-back outcome to select tasks."""
from collections import defaultdict
from functools import lru_cache
from random import Random
from research.phase_iii import suite,assignment_guard
from .matched import require,v

# Family, deliverable, what the model must do, public intervention with an active tool.
TRACKS = {
    'pin-study': ('sampled_receiver','defect_detection','witness.json'),
    'keep-study': ('sampled_receiver','regression_repair','decision.json'),
    'scope-study': ('lin_service','policy_repair','policy.sv'),
    'join-study': ('sampled_service','policy_repair','policy.sv')}
ROLES = {'sampled_receiver':('sampled receiver','decision logic and masking'),
         'lin_service':('LIN service','sequence and service state'),
         'sampled_service':('sampled service','state retention and ordering')}


@lru_cache(None)
def blocks():
    rng = Random(4542)
    out = []
    for profile in TRACKS:
        groups = defaultdict(lambda:defaultdict(list))
        for s in suite.inventory(profile).values():
            bucket = s['kind'] if profile=='pin-study' else s['task']
            groups[bucket][s['condition']].append(s)
        require(len(groups)==6,'Missing design')
        for bucket,conditions in sorted(groups.items()):
            items = conditions[rng.choice(sorted(conditions))]
            require(len(items)==3 and len({s['feedback'] for s in items})==3 and
                    sum(s['feedback']=='category' for s in items)==1 and
                    len({(s['initial'],s['spec'],s['verifier'],v.api.digest(s['limits']))
                         for s in items})==1,'Not a matched block')
            out.append((profile,items))
    return out


def filename(profile,s):
    if profile=='keep-study' and s['encoding']=='S':
        return 'decision.sv'
    return TRACKS[profile][2]


def panel():
    rng = Random(4543)
    for i in range(4):
        for profile,items in rng.sample(blocks(),len(blocks())):
            for s in rng.sample(items,3):
                yield dict(s,trial=f"prior-{i}-{s['trial']}",reference_trial=s['trial'],
                           study=profile,guard=assignment_guard.identity()
                           if filename(profile,s).endswith('.sv') else None)


def materialize(slot,root,prefix=None):
    original,meta,files,g,replay = suite.bind(slot['study'],slot['reference_trial'],root,prefix)
    require(meta['deliverable']==filename(slot['study'],slot)
            and original==dict({k:slot[k] for k in original},trial=slot['reference_trial'])
            and (isinstance(g,assignment_guard.Guard)==bool(slot['guard']))
            and (not slot['guard'] or slot['guard']==assignment_guard.identity()),'Wrong slot')
    return meta,files,g,replay
