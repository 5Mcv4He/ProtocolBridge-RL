"""Regenerate launch, eligibility and public test denominators from a pinned portable release."""
from collections import Counter,defaultdict
from statistics import mean
from pathlib import Path
import argparse
import json
from . import reader
from .reader import require


def stage(cohort):
    """Group by research purpose. Enrollment overlaps in time across sources."""
    if cohort.endswith('-budget'):
        return 'baseline'
    if cohort.endswith(('-repair','-scope')):
        return 'repair_and_measurement'
    if cohort.endswith('-local'):
        return 'localization'
    if cohort in ('page-revised','pixel-revised','pixel-line','page-path'):
        return 'corrected_interface'
    require(cohort=='router-design','Unclassified cohort')
    return 'industrial_route'


def trial(row,d):
    slot = d['slot']
    tests = d['audit']['tests']
    counts = Counter()
    for event in d['trace']:
        if event['executed'] and event['action']['tool']=='test':
            counts[event['observation']['status']] += 1
    require(sum(counts.values())==tests and row['untested']==bool(
            row['submitted'] and row['delivered_public_status'] is None),'Inconsistent public test count')
    if row['submitted']:
        if row['untested']:
            state = 'unseen_no_tests' if tests==0 else (
                'unseen_budget_used' if tests>=slot['limits']['tests'] else 'unseen_budget_left')
        elif row['checked_after_change']:
            state = 'checked_after_last_change'
        else:
            state = 'returned_to_tested_bytes'
    else:
        state = 'unsubmitted'
    return dict(row,stage=stage(row['cohort']),actions=len(d['trace']),engineering_source=row['cohort'].split('-')[0],
                delivery_status=state,any_pass=counts['PASS']>0,
                final_public_pass=row['delivered_public_status']=='PASS',
                first_pass_delivered=bool(row['first']=='PASS' and row['candidate']),
                effective_repair=bool(row['candidate'] and row['repair']),
                unjudged=row['reward'] is None,accepted=row['reward']==1,
                failed=row['reward']==0)


def ratio(a,b):
    return round(a/b,6) if b else None


def split(rows,key):
    groups = defaultdict(list)
    for r in rows:
        groups[r[key]].append(r)
    return groups


def summarize(rows):
    n = len(rows)
    z = {k:sum(r[k] for r in rows) for k in (
        'accepted','failed','unjudged','submitted','candidate','effective_repair','reviewed',
        'actions','edits','invalid_checks','any_pass','pass_then_fail','final_public_pass',
        'first_pass_delivered','identical_edits','restorations','untested','public_checks','tokens',
        'requests','cache','output','interrupted','repeated_checks','denied')}
    require(z['accepted']+z['failed']+z['unjudged']==n,'Coverage')
    z.update(launches=n,judged=n-z['unjudged'],submitted_null=z['submitted']-n+z['unjudged'],
             excluded_success=z['accepted']-z['candidate'],
             distinct_artifacts=len({r['source'] for r in rows if r['submitted']}),
             different_candidates=len({r['source'] for r in rows if r['candidate']}),
             distinct_starts=len({(r['spec'],r['start']) for r in rows}),
             dispositions=Counter(r['disposition'] for r in rows),
             first_test=Counter(str(r['first']) for r in rows),
             final_state=Counter(r['delivery_status'] for r in rows),
             raw_success_per_launch=ratio(z['accepted'],n),
             raw_success_per_submission=ratio(z['accepted'],z['submitted']),
             raw_success_per_binary=ratio(z['accepted'],n-z['unjudged']),
             candidate_per_million=ratio(z['candidate']*1000000,z['tokens']),
             repair_per_million=ratio(z['effective_repair']*1000000,z['tokens']),
             model_wait_s=round(sum(r['request_seconds'] for r in rows),3),
             session_s=round(sum(r['seconds'] for r in rows),3),
             grade_s=round(sum(r['grade_seconds'] for r in rows),3),
             scenario_cny=round((z['cache']+50*(z['tokens']-z['output']-z['cache'])+
                                 200*z['output'])/25e6,6),
             undiscounted_cny=(2*z['tokens']+6*z['output'])/1e6,
             tokens_per_correct=ratio(z['tokens'],z['candidate']),
             tokens_per_chain=ratio(z['tokens'],z['effective_repair']),
             judged_per_million=ratio((n-z['unjudged'])*1000000,z['tokens']),
             session_s_per_chain=ratio(sum(r['seconds'] for r in rows),z['effective_repair']))
    for key in ('config','task','engineering_source','keep_together'):
        groups = split(rows,key)
        z[key] = dict(groups=len(groups),largest=max(map(len,groups.values())),
                      raw_success_equal=round(mean(mean(r['accepted'] for r in g) for g in groups.values()),6))
    for group in ('unseen_budget_used','unseen_budget_left','unseen_no_tests',
                  'returned_to_tested_bytes','checked_after_last_change','unsubmitted'):
        part = [r for r in rows if r['delivery_status']==group]
        z[group] = dict(count=len(part),raw_success=sum(r['accepted'] for r in part),
                        failed=sum(r['failed'] for r in part),any_pass=sum(r['any_pass'] for r in part))
    require(z['submitted_null']>=0 and sum(z[g]['count'] for g in z['final_state'])==n,
            'Wrong submission partition')
    return z


def describe(bundle,pin):
    rows = [trial(r,d) for r,d in reader.load(bundle,pin)]
    return dict(manifest=pin,all=summarize(rows),**{key:{label:summarize(group) for label,group
                in split(rows,key).items()} for key in ('engineering_source','cohort','activity','stage')})


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle',type=Path)
    parser.add_argument('--sha256',required=True)
    args = parser.parse_args()
    print(json.dumps(describe(args.bundle,args.sha256),sort_keys=True,indent=2))
