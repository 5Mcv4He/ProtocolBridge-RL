"""Extend the address challenge to 64 KiB. No extrapolation to stateful faults."""
from research.diagnostic_separation_v1 import challenge as small
from task_families.diagnostics_v1.objects import controls, predict, LEGAL
from task_families.repair_conditions_v2 import require


def challenge(c):
    if 'base' not in c or c['size'] <= 4096:
        return small(c)
    require(c['size'] <= 65536, 'Outside checked domain')
    count = 0
    for size in c['transfer_bytes']:
        start, end = c['base'], c['base'] + c['size']
        for addr in range(start + (-start % size), end - size + 1, size):
            request = [[addr, size]]
            a, b = [predict(c, request, key) for key in LEGAL]
            require(a == b, 'Legal controls disagree')
            values = [predict(c, request, key) for key in controls(c)]
            wrong = [v for v in values if v != a]
            require(len(set(wrong)) == len(wrong), 'Coincident wrong observations')
            count += 1
    require(count, 'Empty contract')
    return dict(status='same_predicate', legal_single_requests=count)
