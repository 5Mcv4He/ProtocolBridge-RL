"""Where did the fault coverage change? Compare applied inputs separately from expected outputs."""
from collections import Counter
import json
from . import atpg_suite as pin, budget
from .audio_suite import require,fingerprint


def inspect(d):
    p = pin.inventory()[d['slot']['task']]
    text = d['initial']['patterns.json']
    checks = []
    for e in d['trace']:
        if not e['executed']:
            continue
        a,obs = e['action'],e['observation']
        if a['tool']=='edit':
            text = a['content']
        if a['tool']!='test' or obs['status'] not in ('FAIL','PASS'):
            continue
        require(fingerprint(text)==obs['source_sha256'],'Tested another file')
        rows = pin.check.parse(p,text)
        category,wrong,mask = pin.check.evaluate(p,rows)
        require(category==obs['category'],'Public outcome drift')
        checks.append(dict(words=sorted(x for x,y in rows),wrong=wrong,mask=mask,
                           passed=category=='pass',delivered=e['observation_delivered']))
    return checks


def report(cohort):
    panels = {}
    for r,d in budget.records(cohort):
        panel = panels.setdefault(r['arm'],Counter())
        panel['trials'] += 1
        checks = inspect(d)
        for old,new in zip(checks,checks[1:]):
            if old['passed'] or not old['delivered']:
                continue
            panel['followups'] += 1
            lost = old['mask'] & ~new['mask']
            gained = new['mask'] & ~old['mask']
            panel['lost_sites'] += bool(lost)
            panel['gained_and_lost'] += bool(gained and lost)
            panel['responses_fixed'] += bool(old['wrong'] and not new['wrong'])
            panel['fixed_but_lost'] += bool(old['wrong'] and not new['wrong'] and lost)
        if not r['repair']:
            continue
        last = checks[-1]
        require(last['passed'] and fingerprint(d['submission'])==r['source'],'No delivery')
        # Count complete chains once. An intervening invalid file has no measured mask.
        failures = [z for z in checks if not z['passed'] and z['delivered']]
        require(failures,'Missing observed failure')
        prev = failures[-1]
        if prev['words']==last['words']:
            require(prev['wrong'] and prev['mask']==last['mask'],'Unexplained success')
            panel['same_stimuli'] += 1
        elif last['mask']!=prev['mask']:
            panel['expanded_detection'] += 1
        else:
            panel['changed_inputs_full_before'] += 1
    return panels


if __name__=='__main__':
    print(json.dumps({label:report(label) for label in ('pin-budget','pin-scope')},indent=2))
