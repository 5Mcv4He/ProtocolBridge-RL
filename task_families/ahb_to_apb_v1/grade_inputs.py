"""Frozen role inputs for candidate grading, separate from historical controls.

All three roles retain directed obligations. Seeds vary data, addresses and
response decisions, not the contract or the reward rule. This is not evidence
of previously unseen model knowledge or a security boundary on its own.
"""
import hashlib
import json
import random
from pathlib import Path
from .contract import validate, map_request
from .generate import vectors

COUNTS = {'public': 12, 'terminal': 24, 'heldout': 24}
COLUMNS = ('write', 'address', 'size_log2', 'data', 'apb', 'local_address',
           'strobe', 'error', 'read_data', 'wait_cycles')


def identity(contract):
    return hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest()


def scenarios(contract, seed, count):
    validate(contract)
    if type(seed) is not int or not 0 <= seed < 2**31 or type(count) is not int or not 0 <= count <= 48:
        raise ValueError('Bounded seed and traffic count required')
    rng = random.Random(seed)
    base, size = contract['base'], contract['size']
    requests = []
    directed = vectors(contract)
    for i, row in enumerate(directed):
        # AHB payload stays lane-positioned. The VIP sequence performs the one
        # required right-justification before the VIP drives the actual lanes.
        requests.append((bool(row['write']), row['address'], 1 << row['size_log2'],
                         rng.getrandbits(32) if row['write'] else 0,
                         bool(row['error']) if row['apb'] else False,
                         (0, 7, 7, 0)[(i-len(directed)+8) % 4] if i >= len(directed)-8 else i % 8))
    for _ in range(count):
        n = rng.choice((1, 2, 4))
        addr = base + rng.randrange(size // n) * n
        wr, err, wait = bool(rng.getrandbits(1)), rng.randrange(4) == 0, rng.randrange(8)
        requests.append((wr, addr, n, rng.getrandbits(32) if wr else 0, err, wait))
        if wr:
            requests.append((False, addr, n, 0, False, rng.randrange(8)))
    memory, result = {}, []
    for wr, addr, n, data, inject, wait in requests:
        mapped = map_request(contract, addr, n, wr, data)
        error = not mapped['apb'] or inject
        if mapped['apb'] and wr and not error:
            for a in range(addr, addr+n):
                memory[a-base] = (data >> (8*(a % 4))) & 255
        word = (addr-base)//4*4
        expected = sum(memory.get(word+i, 0) << (8*i) for i in range(4))
        result.append(dict(write=int(wr), address=addr, size_log2={1: 0, 2: 1, 4: 2}[n], data=data,
                           apb=int(mapped['apb']), local_address=mapped.get('address', 0),
                           strobe=mapped.get('strobe', 0), error=int(error), read_data=expected,
                           wait_cycles=wait if mapped['apb'] else 0))
    return result


def one(contract, role, seed):
    if not isinstance(role, str) or role not in COUNTS:
        raise ValueError('Unknown input role')
    return dict(schema='ahb-candidate-input-v1', role=role, seed=seed,
                random_count=COUNTS[role], contract_sha256=identity(contract),
                vectors=scenarios(contract, seed, COUNTS[role]))


def validate_input(contract, value):
    if not isinstance(value, dict) or json.dumps(value, sort_keys=True) != json.dumps(one(contract, value.get('role'), value.get('seed')), sort_keys=True):
        raise ValueError('Incomplete or altered frozen input')
    return value


def derive(contract, seeds):
    if (not isinstance(seeds, dict) or set(seeds) != set(COUNTS)
            or any(type(v) is not int or not 0 <= v < 2**31 for v in seeds.values())
            or len(set(seeds.values())) != 3):
        raise ValueError('Three distinct bounded role seeds required')
    return {role: one(contract, role, seeds[role]) for role in COUNTS}


def vector_text(value):
    return ''.join('%d %08x %d %08x %d %08x %x %d %08x %d\n' % tuple(row[k] for k in COLUMNS)
                   for row in value['vectors'])


def expectations(value, phase=0):
    rows = value['vectors'][int(phase == 3):]
    return dict(requests=len(rows), apb_transfers=sum(r['apb'] for r in rows),
                errors=sum(r['error'] for r in rows),
                wait_edges=sum(r['wait_cycles'] for r in rows if r['apb']))


def write(contract, seeds, out):
    out = Path(out);out.mkdir(parents=True, exist_ok=False)
    for role, value in derive(contract, seeds).items():
        (out/(role+'.json')).write_text(json.dumps(value, indent=2)+'\n')
