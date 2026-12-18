"""DeepSeek-only blocked assignment. Scores in the new window are not selection inputs."""
from dataclasses import asdict
from random import Random
from .intervention import arm
from .report import buckets, require

# A production window with one completed block per condition. Additional
# replications have distinct block IDs and require their own spending decision.
SAMPLE = (
    'diag_detect_apb_register_mixed_v1',
    'diag_isolate_apb_register_r1_w1c_peers_wait1_v1',
    'diag_detect_fifo_checker_d2_v1',
    'diag_shortest_exchange_fifo_checker_d5_v1',
    'diag_reduce_fifo_checker_d3_v1',
    'trim_a2p_r2_nonpage_small_lanes_v1',
    'register_checker_w1c_v1',
    'two_channel_io_budget_v1',
)


def blocks(rows, keys=SAMPLE, seed=121818, cohort='block1'):
    history=buckets([r for r in rows if r['provider']=='deepseek' and not r['review_condition']],'task')
    rng=Random(seed)
    order=list(keys)
    require(len(set(order))==len(order)>0,'Repeated task')
    rng.shuffle(order)
    slots=[]
    labels=list('ABCD')
    rng.shuffle(labels)
    for cycle in range(4):
        for i,key in enumerate(order):
            priors=history[key]
            r=priors[0]
            require(len(priors)==3 and len({x['condition'] for x in priors})==1 and
                    all(x['reviewed'] for x in priors) and any(x['first']=='FAIL' for x in priors)
                    and any(x['submitted_untested'] for x in priors), 'No baseline signal')
            label=labels[(cycle+i)%4]
            slots.append(dict(task=key,condition=r['condition'],arm=label,
                              trial=f'{cohort}-{cycle:02d}-{i:02d}',
                              limits=asdict(arm(r['test_cap'],label))))
    return slots
