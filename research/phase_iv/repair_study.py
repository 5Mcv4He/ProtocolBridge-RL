"""Matched comparison of real RTL repairs under nested public information."""
import argparse
import json
from pathlib import Path

from . import budget, edge, preserve, diagnosis
from .audio_suite import require,v


def supplement(r,d,prefix):
    public = [e for e in d['trace'] if 'public_sample' in e['observation']]
    messages = [e for e in public if e['observation_delivered']]
    if r['family']=='stereo_mailbox':
        res = preserve.review(d)
        final = res['final']
        fixed = [x for x in res['changes'] if x.get('same_input_fixed')]
    else:
        res = edge.review(d,prefix)
        final = res['delivery']
        fixed = [x for x in res['changes'] if x.get('first_fixed')]
    return dict(parent=d['slot'].get('parent_trial'),trial=r['trial'],arm=r['arm'],
                diagnostic_produced=len(public),diagnostic_received=len(messages),
                changed_after_feedback=len(res['changes']),first_resolved=len(fixed),
                damaged=sum(bool(x['broken']) for x in fixed),
                fully_fixed=sum(x['after']==0 for x in fixed),
                comparable=bool(final and 'broken' in final),
                final_damage=bool(final and final.get('broken')),final=final)


def group(rows,arm):
    values = [r for r in rows if r['arm']==arm]
    return dict(budget.panel(values),**{k:sum(r['effect'][k] for r in values)
        for k in ('diagnostic_produced','diagnostic_received','changed_after_feedback','first_resolved',
                  'damaged','fully_fixed','comparable','final_damage')},
        received=sum(bool(r['effect']['diagnostic_received']) for r in values))


def analyze(label,prefix):
    cohort = label+'-repair'
    data = []
    for r,d in budget.records(cohort):
        require(r['origin']=='model_failure' and r['feedback']==diagnosis.ARMS[r['arm']],
                'Wrong cohort')
        data.append(dict(r,effect=supplement(r,d,prefix)))
    by_arm = {arm:group(data,arm) for arm in diagnosis.ARMS}
    contrasts = {b+'-'+a:budget.compare([r for r in data if r['arm'] in (a,b)],a,b)
                 for a,b in ('AB','BC','CD','AD')}
    total = budget.panel(data)
    cost = v.read(budget.ROOT/(cohort+'.json'))['cost']
    require(cost['tokens']==total['tokens'] and
            cost['undiscounted_micro_cny']==2*total['tokens']+6*total['output'] and
            cost['peak_estimate_micro_cny']==round(total['scenario_cny']*1e6),'Cost mismatch')
    return dict(total=total,arms=by_arm,contrasts=contrasts,changes=[r['effect'] for r in data])


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('label')
    cli.add_argument('--prefix',type=Path)
    args = cli.parse_args()
    print(json.dumps(analyze(args.label,args.prefix),indent=2))
