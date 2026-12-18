"""Paired analysis of optional readings versus the same inline measurement."""
import argparse
import json

from . import budget,instruments
from .audio_suite import require, v


def usage(d):
    asks = observed = given = denials = changed = 0
    exposure = None
    version = d['slot']['initial']
    for e in d['trace']:
        obs = e['observation']
        scope = 'scope' in obs
        if e['action']==dict(tool='read',file='scope.json'):
            asks += 1
            denials += not e['executed']
            scope = e['executed']
        if scope:
            given += 1
            if e['observation_delivered']:
                observed += 1
                exposure = version
        if e['executed'] and e['action']['tool']=='edit':
            version = instruments.fingerprint(e['action']['content'])
            if exposure and exposure!=version:
                changed += 1
                exposure = None
    return dict(requested=asks,refused=denials,produced=given,received=observed,
                sessions_exposed=int(observed>0),changed_after=changed)


def analyze(label):
    cohort = label+'-scope'
    rows = []
    for r,d in budget.records(cohort):
        rows.append(dict(r,measurement=usage(d)))
    arms = {}
    for arm in 'ABCD':
        part = [r for r in rows if r['arm']==arm]
        arms[arm] = dict(budget.panel(part),**{k:sum(z['measurement'][k] for z in part)
                          for k in part[0]['measurement']})
    pairs = ('BC','AB','BD' if label=='pin' else 'DA')
    contrasts = {b+'-'+a:budget.compare([r for r in rows if r['arm'] in (a,b)],a,b)
                 for a,b in pairs}
    total = budget.panel(rows)
    cost = v.read(budget.ROOT/(cohort+'.json'))['cost']
    require(cost['tokens']==total['tokens'] and
            cost['undiscounted_micro_cny']==2*total['tokens']+6*total['output'] and
            cost['peak_estimate_micro_cny']==round(total['scenario_cny']*1e6),'Usage drift')
    return dict(total=total,arms=arms,contrasts=contrasts)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('label',choices=sorted(instruments.SUITES))
    print(json.dumps(analyze(cli.parse_args().label),indent=2))
