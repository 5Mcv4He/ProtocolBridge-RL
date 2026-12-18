"""Check the frozen implication bodies by evaluating all distinguishable two-sample views."""
from collections import Counter
from itertools import product
import json
import operator
import re

from .report import STUDY, ck, load
from .audit import fingerprint, require

OPS = {'==':operator.eq,'!=':operator.ne,'||':operator.or_,'&&':operator.and_}


def pair(side):
    """Recognize the frozen operands only, including the historical nested grouping."""
    side = side.strip()
    if side.startswith('(') and side.endswith(')'):
        side = side[1:-1].strip()
    parts = re.split(r'(&&|\|\||==|!=)',side)
    require(len(parts) in (1,3),'Unreviewed operator combination')
    redundant = False
    atoms = []
    for token in parts[::2]:
        key = token.strip()
        if key=='(^data)':
            redundant = True
            key = '^data'
        atoms.append(key)
    def evaluate(row):
        def atom(k):
            if k.startswith('!'):
                return not row[k[1:]]
            return row[k]
        if len(atoms)==1:
            return atom(atoms[0])
        return OPS[parts[1]](atom(atoms[0]),atom(atoms[1]))
    return evaluate,redundant


def table(task):
    if task.startswith('swd_'):
        for park,last,line,oe in product((False,True),repeat=4):
            if not (park and last):
                yield dict(park=park,last=last,line_bit=line,oe=oe,reset=False)
    else:
        # The only allowed projection of the eight data bits is their reduction XOR.
        projected = {bin(x).count('1')%2 for x in range(256)}
        for valid,parity,x in product((False,True),(False,True),sorted(projected)):
            yield {'valid':valid,'parity':parity,'^data':bool(x),'reset':False}


def analyze(task,source):
    lhs,op,rhs = re.split(r'(\|->|\|=>)',source.strip().removesuffix(';'))
    trigger,bad_left = pair(lhs)
    consequent,bad_right = pair(rhs)
    swd = task.startswith('swd_')
    pulse = task.startswith('serial_pulse_')
    require(swd or pulse or task.startswith(('serial_even_','serial_odd_')),'Unreviewed goal')
    samples = list(table(task))
    reset = dict(samples[0],reset=True)
    seen = Counter()
    for a,b in product([reset]+samples,repeat=2):
        # In this SWD slice the next tick following a marker is a gap.
        if swd and not a['reset'] and (a['park'] or a['last']) and (b['park'] or b['last']):
            continue
        condition = (a['park'] or a['last']) if swd else a['valid']
        expected_hit = not a['reset'] and condition
        hit = not a['reset'] and trigger(a)
        expected_error = actual_error = None
        if expected_hit:
            if swd or pulse:
                if not b['reset'] and b['oe' if swd else 'valid']:
                    expected_error = 1
            elif (a['parity'] ^ a['^data']) != ('odd' in task):
                expected_error = 0
        if hit:
            if op=='|->' and not consequent(a):
                actual_error = 0
            elif op=='|=>' and not b['reset'] and not consequent(b):
                actual_error = 1
        seen['pairs'] += 1
        seen['required'] += expected_hit
        seen['violations'] += expected_error is not None
        seen['wrong_trigger'] += expected_hit!=hit
        if actual_error!=expected_error:
            seen['missed'] += expected_error is not None
            seen['false_alarm'] += actual_error is not None
    require(0<seen['violations']<seen['required']<seen['pairs'],'Vacuous schedule')
    return dict(redundant=bad_left or bad_right,**seen,
                correct=not any(seen[x] for x in ('wrong_trigger','missed','false_alarm')))


def review():
    for row in load()[0]:
        if row['file']!='property.sv' or not row['submitted']:
            continue
        doc = ck.read(STUDY/'training'/(row['trial']+'.json'))
        source = doc['submission']
        require(fingerprint(source)==row['source'],'Source changed')
        obs = analyze(row['task'],source)
        yield dict(trial=row['trial'],task=row['task'],original=row['reward'],**obs)


if __name__=='__main__':
    rows = list(review())
    print(json.dumps(dict(correct=sum(r['correct'] for r in rows),checked=len(rows),
                          investigate=[r for r in rows if not r['correct'] or r['original']!=1]),indent=2))
