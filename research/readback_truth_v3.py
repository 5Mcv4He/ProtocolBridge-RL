"""Check discriminating power of each byte replay against the bounded scoreboard grammar."""
import argparse
import itertools
import json
from pathlib import Path

from task_families.serial_assertions_v1.captures import ROLES, token
from task_families.spmi_scoreboard_v1.gate import CAPTURE, read, sha, require
from task_families.spmi_scoreboard_v1.score import schedule


def truth():
    # Evaluate all eight binary contexts, independently of how often they occur.
    masks = {}
    for r, k, eq in itertools.product(range(2), repeat=3):
        terms = (r, not r, k, not k, 0, 1, eq, not eq, eq, not eq)
        masks[r,k,eq] = terms
    return masks


def functions():
    rows = truth()
    for size in range(1,4):
        for code in itertools.product(range(10),repeat=size):
            yield sum(1<<n for n,row in enumerate(rows.values()) if all(row[i] for i in code))


def evaluate(events):
    masks = list(truth())
    required = 1 << masks.index((1,1,0))
    active = 0
    seen = {}
    slots = set(itertools.product((0,1),range(4)))
    for r,t,b,o,v,k,alarm in events:
        key = t,b+o
        known = key in seen
        eq = seen.get(key,0)==v
        active |= 1 << masks.index((int(r),int(known),int(eq)))
        require(known==k and bool(alarm)==(r and known and not eq),'Ledger disagreement')
        if not r:
            seen[key] = v
        lows = (b,o,b+o,o+b)
        slots = {(i,j) for i,j in slots if (t if i else 0)==t and lows[j]==b+o}
    options = list(functions())
    winners = [v for v in options if not (v^required)&active]
    return dict(contexts=bin(active).count('1'), slots=len(slots), alarm_functions=len(set(options)),
                alarm_forms=len(options), matching_forms=len(winners), false_functions=len(set(winners)-{required}),
                spurious_slots=len(slots-{(1,2),(1,3)}))


def report(bank):
    require(set(bank)==set(ROLES) and token(bank)==read(CAPTURE)['bank'],'Unmatched ledger')
    return dict(source=sha(__file__),capture=sha(CAPTURE),
                rows={role:evaluate(schedule(bank[role])) for role in ROLES},
                scope='Two-state samples. A wrong slot fails independently before the alarm can compensate. '
                      'Operand order counted separately. Mutations are generated on replay.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ledger',type=Path)
    print(json.dumps(report(read(parser.parse_args().ledger)),indent=2))
