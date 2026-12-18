"""Prospective budget experiment. One permutation of test allowances per start."""
from dataclasses import asdict
from itertools import permutations

from research.phase_ii import repairs
from research.phase_ii.intervention import Limits, require
from research.phase_ii.report import load

GENERATED = (
    ('apb_register_r1_mixed_four_wait1_v1', True),
    ('a2p_r2_carry_small_lanes_v1', True),
    ('apb_register_status_v1', False),
    ('a2p_r1_top_lanes_v1', False),
    ('apb_register_r1_w1c_peers_wait0_v1', False),
    ('a2pr_two_targets_v1', False),
)


def starts():
    records = {r['task']:r for r in load()[0] if r['kind']=='generated'}
    fixes = {r['task']:item for r, item in repairs.inventory()}
    for key, repair in GENERATED:
        row = records[key]
        require(row['test_cap']==2 and not row['review_condition'], 'Unqualified source')
        z = fixes[key] if repair else row
        yield dict(task=key, condition=z['condition'], initial=z['initial'], spec=z['spec'],
                   origin=z['trial'] if repair else None)


def allocation():
    order = list(permutations((2,4,6)))
    cases = list(starts())
    require(len(cases)==len(order), 'Unbalanced order')
    return [dict(**case, trial=f'generated-{i}-{j}', arm=f'T{seq[i]}',
                 limits=asdict(Limits(seq[i], False)), feedback='category')
            for i in range(3) for j,(case,seq) in enumerate(zip(cases, order))]
