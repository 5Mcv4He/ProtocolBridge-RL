"""Evaluate intervention and sampling yield on the same prospective trial union."""
from collections import Counter
from pathlib import Path
import argparse
import json

from . import allocation,budget,repair_study
from .audio_suite import v,require


def outcome(r,d,prefix):
    slot = d['slot']
    effect = repair_study.supplement(r,d,prefix)
    spots = []
    follow = 0
    prior = False
    for e in d['trace']:
        obs = e['observation']
        if not e['executed']:
            continue
        if prior and e['action']['tool']=='edit':
            follow += 1
            prior = False
        info = obs.get('public_sample',{})
        if 'first_new_damage_vs_initial' in info:
            damaged = info['first_new_damage_vs_initial']
            require(r['arm']=='E' and (damaged is not None)==bool(
                info['mismatched_output_bits_vs_initial']['broken']),'Unexpected extent')
            if damaged and e['observation_delivered']:
                spots.append(damaged)
                prior = True
    return dict(r,effect=effect,pointed=len(spots),edited_after_pointer=follow,
                policies=slot['policies'])


def costs(rows):
    z = budget.panel(rows)
    def per_million(k):
        return round(1e6*z[k]/z['tokens'],2)
    return dict(z,contracts=len({r['task'] for r in rows}),defects=len({r['origin'] for r in rows}),
                solutions_per_million=per_million('candidate'),repairs_per_million=per_million('repair'),
                exposed=sum(r['pointed']>0 for r in rows),locations=sum(r['pointed'] for r in rows),
                edit_followed=sum(r['edited_after_pointer'] for r in rows),
                **{k:sum(r['effect'][k] for r in rows) for k in (
                   'damaged','first_resolved','fully_fixed','comparable','final_damage')})


def study(label,prefix):
    cohort = label+'-local'
    rows = [outcome(r,d,prefix) for r,d in budget.records(cohort)]
    total = costs(rows)
    amounts = v.read(budget.ROOT/(cohort+'.json'))['cost']
    require(amounts['tokens']==total['tokens'] and
            amounts['undiscounted_micro_cny']==2*total['tokens']+6*total['output'] and
            amounts['peak_estimate_micro_cny']==round(total['scenario_cny']*1e6),'Charge drift')
    groups = {arm:costs([r for r in rows if r['arm']==arm]) for arm in allocation.ARMS}
    effects = {b+'-'+a:budget.compare([r for r in rows if r['arm'] in (a,b)],a,b)
               for a,b in ('BC','CE','BE')}
    policies = {}
    intersections = Counter()
    for r in rows:
        if r['arm']=='B':
            intersections['+'.join(r['policies'])] += 1
    for policy in ('low_tokens','coverage','recovery'):
        sample = [r for r in rows if policy in r['policies']]
        require(len(sample)==54 and len({r['condition'] for r in sample})==18,'Unequal panel')
        policies[policy] = costs(sample)
    return dict(source=label,total=total,arms=groups,paired=effects,portfolios=policies,
                intersections=intersections)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source',choices=allocation.SEEDS)
    cli.add_argument('--prefix',type=Path)
    args = cli.parse_args()
    print(json.dumps(study(args.source,args.prefix),indent=2))
