"""Measure delivery reminders at a fixed 8-test / 20-action allowance."""
from collections import Counter
import json

from . import reserve, reduction_study as study
from .exchange import require,v


def observe(data):
    row = study.observe(data,reserve.red.seeds()[data['slot']['task']])
    shown = []
    for step in data['trace']:
        msg = step['observation'].get('delivery_reminder')
        if msg is None:
            continue
        left = 20-step['action_index']
        require(row['arm'].endswith('+') and 0<left<=4 and
                msg['actions_left']==left,'Unexpected reminder')
        if step['observation_delivered']:
            shown.append(step['action_index'])
    return dict(row,exposed=bool(shown),delivered=len(shown),
                exhausted=not row['submitted'] and row['actions']==20)


def audit(folder):
    slots = list(reserve.allocation())
    require(len(slots)==80 and {s['trial'] for s in slots}=={p.stem for p in folder.glob('*.json')},
            'Incomplete matrix')
    seen = set()
    for s in slots:
        d = v.read(folder/(s['trial']+'.json'))
        require(d['slot']==s, 'Mismatched arm')
        for call in d['calls']:
            key = call['response']['id']
            require(key not in seen,'Reused response')
            seen.add(key)
        yield observe(d)


def compare(rows):
    result = {}
    groups = {}
    for arm in ('Z-','Z+','R-','R+'):
        g = [r for r in rows if r['arm']==arm]
        groups[arm] = {r['condition']:r for r in g}
        require(len(groups[arm])==len(g)==20,'Unbalanced arm')
        result[arm] = {k:round(sum(r[k] for r in g),4) for k in (
            'starts','requests','tokens','cache_tokens','seconds','grade_seconds','tests','actions',
            'submitted','submitted_untested','exposed','delivered','exhausted','success',
            'separates','repair_opportunity_chain','lost')}
        result[arm]['outcomes'] = Counter(r['outcome'] for r in g)
    for key in 'ZR':
        baseline,reminder = groups[key+'-'],groups[key+'+']
        require(set(baseline)==set(reminder),'Broken pairing')
        result[key] = {k:Counter(int(reminder[c][k])-int(r[k]) for c,r in baseline.items())
                       for k in ('submitted','separates','success')}
    return result


if __name__=='__main__':
    print(json.dumps(compare(list(audit(reserve.red.wave.ROOT/'reserve-study'))),indent=2))
