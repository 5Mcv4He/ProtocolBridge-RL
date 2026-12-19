"""Follow-up of original 20-action conditions, preserving native drivers and limits."""
from collections import defaultdict
from random import Random
from pathlib import Path
from math import ceil

from research.phase_iv import suite, delivery
from .matched import require,v

PROFILES = ('burst-scope','page-revised','pixel-revised','scan-budget','stereo-budget','pin-budget')
SOURCE = Path('experiments/phase-iv5/repeat-selection.json')


def options():
    for profile in PROFILES:
        for name,s in suite.index(profile).items():
            # Never consume the last contract reserved for prospective evaluation.
            if s['feedback']!='category' or s['task']==contracts(profile)[-1]:
                continue
            code = delivery.configuration(s,suite.CAPABILITIES[suite.family(profile)][2])
            yield profile,code,s


def contracts(profile):
    return list(dict.fromkeys(s['task'] for s in suite.index(profile).values()))


def choose(rows, quota=4, repeats=4, tokens=14500000):
    """Alternate discordant and concordant pairs. Distinct tasks and starts first."""
    prior = defaultdict(list)
    for r in rows:
        if r['status']=='current':
            prior[r['config']].append(r)
    pairs = defaultdict(dict)
    for profile,key,s in options():
        limits = s['limits']
        require(limits['actions']==limits['requests']==20,'Budget drift')
        pair = pairs[profile,s['task'],s['origin']]
        cap = limits['tests']
        require(cap not in pair and prior[key],'Missing history')
        pair[cap] = key,s
    menu = defaultdict(list)
    for (profile,task,origin),pair in sorted(pairs.items()):
        require(set(pair)=={2,4},'Missing arm')
        ids = [pair[t][0] for t in (2,4)]
        groups = [prior[k] for k in ids]
        if any(all(r['reward'] is None for r in g) for g in groups):
            continue
        values = [sum(r['reward']==1 for r in g)/len(g) for g in groups]
        state = 'discordant' if values[0]!=values[1] else 'ceiling' if values[0] else 'floor'
        demand = sum(max(r['tokens'] for r in g) for g in groups)
        cost = ceil(repeats*max(demand,28000)*1.35)
        menu[profile].append(dict(profile=profile,task=task,origin=origin,state=state,
            forecast=cost,configs=ids,prior=[[r['trial'] for r in g] for g in groups],
            seconds=sum(max(r['seconds'] for r in g) for g in groups)*repeats,
            grader_seconds=sum(max(r['grade_seconds'] for r in g) for g in groups)*repeats))
    selected = []
    total = 0
    for goal in (['discordant','floor','ceiling','discordant']*quota)[:quota]:
        for profile in PROFILES:
            used = [x for x in selected if x['profile']==profile]
            pool = [x for x in menu[profile] if x['task'] not in {b['task'] for b in used}
                    and total+x['forecast']<=tokens]
            if not pool:
                continue
            def rank(x):
                return (x['state']!=goal, x['origin'] in {b['origin'] for b in used},
                        sum(map(len,x['prior'])), x['forecast'], x['configs'])
            pick = min(pool,key=rank)
            total += pick['forecast']
            selected.append(pick)
    return dict(blocks=selected,quota=quota,repeats=repeats,forecast=total,budget=tokens,
                version='native-repeat-1',seed=4518)


def panel(plan=None):
    if plan is None:
        plan = v.read(SOURCE)
    rng = Random(plan['seed'])
    catalog = {code:(prof,s) for prof,code,s in options()}
    seen = set()
    for rep in range(plan['repeats']):
        for b in rng.sample(plan['blocks'],len(plan['blocks'])):
            pair = [catalog[k] for k in b['configs']]
            first,last = [s for _,s in pair]
            require(first['limits']['tests']==2 and dict(first['limits'],tests=4)==last['limits']
                    and all(first[k]==last[k] for k in ('initial','spec','verifier','task','feedback'))
                    and all(prof==b['profile'] and s['task']==b['task'] and s['origin']==b['origin']
                            for prof,s in pair),'Unpaired repeat')
            for prof,s in rng.sample(pair,2):
                key = f"repeat-{rep}-{s['trial']}"
                require(key not in seen,'Duplicate allocation')
                seen.add(key)
                yield dict(s,trial=key,prior_trial=s['trial'],profile=prof)


def materialize(slot,root,prefix=None):
    p,t = slot['profile'],slot['prior_trial']
    require(p in PROFILES and dict(suite.index(p)[t],trial=slot['trial'],profile=p,
                                  prior_trial=t)==slot,'Changed original')
    return suite.materialize(p,t,root,prefix)
