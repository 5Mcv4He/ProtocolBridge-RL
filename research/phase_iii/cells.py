"""Matched conditions and analysis for sampled logic programs."""
from dataclasses import asdict
from itertools import product
import json

from task_families.sampled_cell import controls, generate, verify
from . import observe, exchange
from .exchange import v, fingerprint, require


def conditions():
    for j in range(3):
        for i,k in enumerate(generate.RULES):
            c = generate.Cell(k)
            name = ('constant_high','priority_or_state','ignore_settling')[(i+j)%3]
            seed = dict(controls.examples(c))[name].decode()
            yield c, name, seed, f'cell-{j}-{i}'


def pair(slots):
    """Balance which arm goes first both within each six-task round and overall."""
    require(len(slots)==18 and len({z['condition'] for z in slots})==18,'Need all starts')
    for idx,(slot,(c,name,seed,label)) in enumerate(zip(slots,conditions())):
        require(slot['task']==c.name and slot['trial']==label and slot['origin']==name
                and slot['initial']==fingerprint(seed) and slot['spec']==fingerprint(c.spec())
                and slot['limits']==asdict(v.Limits(4,False)), 'Unmatched baseline')
        for j in range(2):
            info = (idx+j+idx//6)%2
            yield dict(slot, trial=f'pair-{idx:02d}-{j}', arm='B' if info else 'A',
                       feedback=observe.CELL if info else 'category')


def failures(cell, text):
    """Compare the serialized terms with all input combinations, including reset."""
    terms = verify.parse(cell,text.encode())
    if terms is None:
        return None
    missed, extra = [], []
    for bits in cell.rows():
        key = ''.join(map(str,bits))
        result = any(all(y=='-' or y==x for x,y in zip(key,s)) for s in terms)
        if result!=cell.truth(bits):
            (extra if result else missed).append(key)
    return set(missed+extra)


def analyze(data):
    row = exchange.replay(data)
    cell = generate.Cell(row['kind'])
    require(cell.name==row['task'] and data['initial']['spec.md']==cell.spec(), 'Contract drift')
    source = data['initial']['decision.json']
    original = failures(cell,source)
    require(original, 'Vacuous initial defect')
    delivered = []
    for e in data['trace']:
        if not e['executed']:
            continue
        a, obs = e['action'], e['observation']
        if a['tool']=='edit':
            source = a['content']
        if a['tool']=='test':
            bad = failures(cell,source)
            require(obs['status']==('INVALID' if bad is None else 'FAIL' if bad else 'PASS'),
                    'Public truth drift')
            if observe.CELL in obs and e['observation_delivered']:
                z = obs[observe.CELL]['pins']
                key = ''.join(str(z[k]) for k in cell.pins)
                require(key==min(bad),'Incorrect first public difference')
                delivered.append(key)
    out = dict(start_errors=len(original), hints=len(delivered),
               repeated_hints=len(delivered)-len(set(delivered)),
               corrected=None, introduced=None, remaining=None, fixed_hints=None)
    if row['submitted']:
        final = failures(cell,data['submission'])
        require(source==data['submission'] and row['reward']==(None if final is None else int(not final)),
                'Final truth drift')
        if final is not None:
            out.update(corrected=len(original-final), introduced=len(final-original),
                       remaining=len(final), fixed_hints=len(set(delivered)-final))
    return dict(row, **out)
