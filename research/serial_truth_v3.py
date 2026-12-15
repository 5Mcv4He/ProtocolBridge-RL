"""Challenge the finite serial banks over all side functions of both property grammars."""
import json
from itertools import product
from pathlib import Path
import operator

from task_families.serial_assertions_v1.gate import OBJECTS, SIGNALS
from task_families.serial_assertions_v1.captures import token
from task_families.serial_assertions_v1.property import schedule
from task_families.diagnostics_v3.pool import read, require, sha

# Enabled states only. A row index encodes valid, parity and reduction XOR.
VALID, PARITY, XOR, ALL = 240, 204, 170, 255


def sides():
    atoms = {VALID, PARITY, XOR, 0, ALL, ALL ^ VALID, ALL ^ PARITY}
    return atoms | {op(x, y) for x, y in product(atoms, repeat=2)
                    for op in (operator.and_, operator.or_, operator.xor, lambda x, y: ALL ^ x ^ y)}


def challenge(frames, kind):
    rows, due, failures = schedule(frames, kind)
    # Compute truth table restrictions per observation. A conflict means no
    # side function can satisfy all observations with that implication delay.
    trigger = set(sides())
    possible = [set(sides()), set(sides())]
    events, errors = set(due), set(failures)
    states = [1 << (4 * v + 2 * p + (bin(d).count('1') % 2)) for _, v, d, p in rows]
    for index, (reset, *_) in enumerate(rows):
        if not reset:
            trigger = {f for f in trigger if bool(f & states[index]) == (index in events)}
            for delay, checks in enumerate(possible):
                active = index-delay in events
                if active:
                    checks.intersection_update({f for f in checks if bool(f & states[index]) != (index in errors)})
                elif index in errors:
                    checks.clear()
    # Independently require exactly valid and the specified relation on all
    # possible enabled inputs, including data values absent from the capture.
    correct = dict(pulse=ALL ^ VALID, odd=PARITY ^ XOR, even=ALL ^ PARITY ^ XOR)[kind]
    expected_delay = int(kind == 'pulse')
    mask = ALL if expected_delay else VALID
    accepted = list(product(trigger, [(delay, f) for delay, fs in enumerate(possible) for f in fs]))
    leaks = sum(t != VALID or delay != expected_delay or ((f ^ correct) & mask) != 0
                for t, (delay, f) in accepted)
    return dict(functions=len(sides()), combinations=2*len(sides())**2,
                matching=len(accepted), outside_contract=leaks,
                canonical=(VALID, (expected_delay, correct)) in accepted)


def run(private):
    bank = read(private)
    require(token(bank) == read(SIGNALS)['banks_sha256'], 'Wrong captures')
    return dict(signals=sha(SIGNALS), script=sha(__file__),
                results={k:{r:challenge(data['frames'], k) for r, data in bank[obj].items()}
                         for k, obj in OBJECTS.items()})


if __name__ == '__main__':
    import sys
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
