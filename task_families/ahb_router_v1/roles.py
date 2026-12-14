"""Directed routed obligations plus separate seeded traffic per evaluation role."""
import hashlib
import json
import random
from .contract import validate, mapped
from .materials import input_rows

COUNTS = {'public': 8, 'terminal': 20, 'heldout': 20}


def traffic(c, target, seed, count):
    rng = random.Random(seed)
    rows = input_rows(c,target)
    for row in rows:
        if row['write']:
            row['data']=rng.getrandbits(32)
    # Alternate targets, following every write with a readback on that target.
    # Random tail addresses include interior words, not just aperture edges.
    for i in range(count):
        index = (i+target)%len(c['windows'])
        base,size = c['windows'][index]
        width = rng.choice(c['transfer_bytes'])
        address = base + rng.randrange(size//width)*width
        for wr in (True,False):
            m = mapped(c,address,width,wr)
            rows.append(dict(write=int(wr),address=address,size_log2={1:0,2:1,4:2}[width],
                             data=rng.getrandbits(32) if wr else 0,apb=1,
                             local_address=m['local_address'],strobe=m['strobe'],
                             error=int(wr and rng.randrange(4)==0),wait=rng.randrange(8),target=index))
    # Recompute readback from whole words using byte enables. Never use the
    # candidate's decode, or the read values of the original directed suite.
    words = {}
    for row in rows:
        key = row['target'],row['local_address']
        if row['write'] and row['apb'] and not row['error']:
            mask = sum(255<<(8*j) for j in range(4) if row['strobe'] & (1<<j))
            words[key] = (words.get(key,0) & ~mask) | (row['data'] & mask)
        row['read_data'] = words.get(key,0)
    if len(rows)>160:
        raise ValueError('Traffic outside bounded ledger')
    return rows


def one(c,role,seed):
    validate(c)
    if role not in COUNTS or type(seed)!=int or not 0<=seed<2**31:
        raise ValueError('Invalid role or seed')
    return dict(schema='routed-input-v1',role=role,seed=seed,
                contract_sha256=hashlib.sha256(json.dumps(c,sort_keys=True).encode()).hexdigest(),
                suites=[traffic(c,i,seed,COUNTS[role]) for i in range(len(c['windows']))])


def derive(c,seeds):
    if set(seeds)!=set(COUNTS) or len(set(seeds.values()))!=3:
        raise ValueError('Distinct role seeds required')
    return {k:one(c,k,seeds[k]) for k in COUNTS}
