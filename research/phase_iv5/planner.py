"""Deterministic selection of complete blocks from a released matched study."""
from collections import Counter
from math import ceil
from random import Random
import argparse
import json
from pathlib import Path

from . import matched
from .report import strata, counts
from .inventory import require, v


def diagnose(group):
    z = counts(group)
    reasons = []
    if z['records'] < 5:
        reasons.append('small_sample')
    if not z['success'] and not z['failed']:
        reasons.append('review_null')
    elif not z['success']:
        reasons.append('decompose_failure')
    elif not z['failed']:
        reasons.append('challenge_ceiling')
    else:
        reasons.append('mixed')
    if z['untested']:
        reasons.append('untested_delivery')
    if any(r.get('stop')=='action_limit' for r in group):
        reasons.append('action_limit')
    if any(r.get('public_gap') for r in group):
        reasons.append('review_public_gap')
    return reasons


def rank(group, use):
    z = counts(group)
    if use == 'benchmark':
        return (z['records'],z['null'],z['tokens'])
    if use == 'research':
        return (-sum(r.get('stop')=='action_limit' for r in group),
                -z['untested'], -z['failed'],z['tokens'])
    require(use=='production','Unknown purpose')
    return (-z['repair']/max(1,z['tokens']),-z['success']/max(1,z['tokens']),z['null'])


def propose(rows, use, quota, repeats, token_budget, seed=4502):
    """Use all launches for forecasts. Never use held-out evaluations."""
    require(quota>0 and repeats>0 and token_budget>0,'Positive limits required')
    require(len({r['trial'] for r in rows})==len(rows),'Repeated trial')
    source = list(matched.panel('matched-r1',[1,2,4,6],3,461))
    require([r['trial'] for r in rows]==[s['trial'] for s in source],'Need complete first round')
    for r,s in zip(rows,source):
        require(r['condition']==s['condition'] and r['limits']==s['limits']
                and r['task']==s['task'] and r['activity']==s['origin']
                and r['family']==s['kind'],'Stale inputs')
    arms = [(10,2),(10,4),(16,2),(16,4)] if use=='research' else [(10,2)]
    cases = strata(rows, ['family','task','activity'])
    by_source = {}
    for key,group in cases.items():
        by_source.setdefault(key[0],[]).append((rank(group,use),key))
    rng = Random(seed)
    blocks = []
    used = 0
    # One new contract per source before revisiting another starting state.
    for level in range(quota):
        for family in sorted(by_source):
            queue = sorted(by_source[family])
            ordered = []
            for _,key in queue:
                if key[1] not in {prior[1] for prior in ordered}:
                    ordered.append(key)
            ordered.extend(k for _,k in queue if k not in ordered)
            if level>=len(ordered):
                continue
            key = ordered[level]
            group = cases[key]
            slot = next(s for s in source if s['condition']==group[0]['condition'])
            count = len(arms)*repeats
            # Historical peak at ten actions, scaled by the offered action limits.
            forecast = ceil(max(r['tokens'] for r in group)*sum(a/10 for a,t in arms)*repeats)
            if used+forecast>token_budget:
                continue
            used += forecast
            blocks.append(dict(template=slot, reasons=diagnose(group), estimate=forecast,
                               starts=count, prior_tokens=sum(r['tokens'] for r in group),
                               prior_seconds=sum(r['seconds'] for r in group),
                               prior_grade_seconds=sum(r['grade_seconds'] for r in group)))
    slots = []
    for rep in range(repeats):
        for b in rng.sample(blocks,len(blocks)):
            old = b['template']
            for actions,tests in rng.sample(arms,len(arms)):
                limits = dict(old['limits'],requests=16,actions=actions,tests=tests)
                trial = f"{use}-{old['task']}-{old['origin']}-{rep}-{actions}-{tests}"
                slots.append(dict(old,trial=trial,limits=limits))
    require(len({s['trial'] for s in slots})==len(slots),'Repeated job')
    return dict(schema='matched-selection-1',purpose=use,seed=seed,quota=quota,repeats=repeats,
                evidence=v.api.digest(rows),planned_tokens=used,token_budget=token_budget,
                blocks=blocks,plan_order=slots)


def pending(plan, ledger):
    """Never redispatch a started or uncertain request."""
    known = {s['trial']:s for s in plan['plan_order']}
    seen = set()
    for record in ledger:
        name = record['trial']
        require(name not in seen and name in known and record['slot']==v.api.digest(known[name])
                and record['state'] in ('started','complete','interrupted','uncertain'),'Bad receipt')
        seen.add(name)
    return [s for k,s in known.items() if k not in seen]


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('results',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--use',choices=['benchmark','research','production'],required=True)
    p.add_argument('--quota',type=int,default=4)
    p.add_argument('--repeats',type=int,default=2)
    p.add_argument('--tokens',type=int,required=True)
    a = p.parse_args()
    result = propose(v.read(a.results),a.use,a.quota,a.repeats,a.tokens)
    with a.output.open('x') as f:
        json.dump(result,f,sort_keys=True,indent=2)
