"""Exact finite probe space, separate from model results and industrial evidence.

A pair of devices remains indistinguishable iff its readbacks agree on both
words, for every probe. Count intersections of equality relations instead of
materializing all 2**144 ordered pairs of two 72-bit probes.
"""
import json
from collections import Counter
from itertools import combinations
from pathlib import Path
from task_families.register_probes_v1.oracle import DEVICES, predict

LABELS = ('legal', *DEVICES[2:])
PAIRS = tuple(combinations(range(len(LABELS)),2))


def collisions(observations):
    return frozenset((i,j) for i,j in PAIRS if observations[i]==observations[j])


def word(index):
    """All strobe values and all assignments to actually writable data bits."""
    positions = [i for i in range(32) if (0xa50000a5,0x01010101)[index] & (1<<i)]
    counts = Counter()
    for enable in range(16):
        for bits in range(1<<len(positions)):
            data = sum(1<<i for n,i in enumerate(positions) if bits & (1<<n))
            row = [0,0,0,0]
            row[2*index:2*index+2] = [enable,data]
            observed = [predict(row,dev)[index] for dev in LABELS]
            counts[collisions(observed)] += 1
    return counts


def combine(left, right):
    combined = Counter()
    for a, n in left.items():
        for b, m in right.items():
            combined[a & b] += n*m
    return combined


def describe(space):
    detects = sum(n for equal,n in space.items() if all(i!=0 for i,j in equal))
    return dict(weight=sum(space.values()),detect=detects,isolate=space[frozenset()],
                detect_only=detects-space[frozenset()],partitions=len(space))


def census():
    rw, clear = word(0), word(1)
    single = combine(rw,clear)
    double = combine(single,single)
    return dict(scope='Uniform over two four-bit strobes and 12 writable data bits per probe. '
                      'Ordered pairs with replacement and independent reset. Exact oracle counts only. '
                      'No claims about model probabilities, verifier acceptance or industrial coverage.',
                one=describe(single),two=describe(double),
                lane_condition='If bits 0 and 3 of RW strobe match in every probe, '
                               'reversal is invisible. Unequal bits alone are not sufficient for isolation.')


if __name__ == '__main__':
    print(json.dumps(census(),indent=2))
