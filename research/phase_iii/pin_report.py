"""Optional public diagnostics for real-fault reproduction. No target oracle."""
import json
from functools import lru_cache
from . import witness as w
from .cells import v, require

FORMAT = 'input_constraint_v1'
PINS = 'observed_pins_v1'


def report(c,raw,signal):
    size = len(c.cell.pins)
    count = len(w.GOALS[c.goal])
    if len(raw)>128 or not raw.isascii():
        return dict(rule='ASCII at most 128 bytes',bytes=len(raw))
    try:
        rows = json.loads(raw.decode('ascii'))
    except ValueError:
        return dict(rule='JSON array')
    if type(rows) is not list or len(rows)!=count:
        return dict(rule='array size',required=count,
                    received=len(rows) if type(rows) is list else None)
    for i,word in enumerate(rows,1):
        if type(word) is not str or len(word)!=size or not set(word)<={'0','1'}:
            return dict(row=i,rule='concrete binary string',bits=size)
        if word[3]!='0':
            return dict(row=i,rule='reset must be 0',column=4,received=word[3])
    if signal:
        # Show only the published implementation. No reference bit or suggested edit.
        terms = json.loads(c.faulty)
        observed = []
        for word in rows:
            matches = [j for j,t in enumerate(terms,1)
                       if all(p=='-' or p==bit for p,bit in zip(t,word))]
            observed.append(dict(pins=dict(zip(c.cell.pins,map(int,word))),
                                 matching_terms=matches, output=int(bool(matches))))
        return dict(observed=observed)


@lru_cache(maxsize=1)
def catalog():
    return {c.name:c for c in w.catalog()}


def attach(s,slot):
    key = slot['feedback']
    c = catalog()[slot['task']]
    require(s.actions==0 and key in (FORMAT,PINS) and s.task['task_id']==c.name and
            s.filename=='witness.json' and (s.work/'spec.md').read_text()==c.spec(),
            'Incompatible diagnostic')
    base = s.handle

    def handle(action):
        result = base(action)
        if result.get('status') in ('INVALID','FAIL'):
            path = s.work/s.filename
            require(action=={'tool':'test'} and result is s.trace[-1]['observation']
                    and v.sha(path)==result['source_sha256'],'Unbound diagnostic')
            raw = path.read_bytes()
            info = report(c,raw,key==PINS)
            require((c.parse(raw) is None)==(result['status']=='INVALID')==
                    (info is not None and 'rule' in info),'Invalid feedback')
            if info is not None:
                result['public_input'] = info
                v.save(s.out/'trace.json',s.trace)
        return result
    s.handle = handle


def allocation(pool):
    for i,slot in enumerate(w.allocation(pool)):
        # Six orders in near balance. Interleave arms separately for each parent goal.
        from itertools import permutations
        order = list(permutations(('A','L','P')))[i%6]
        for j,arm in enumerate(order):
            yield dict(slot,arm=arm,trial=f'pin-{i:02d}-{j}',
                       feedback={'A':'category','L':FORMAT,'P':PINS}[arm])
