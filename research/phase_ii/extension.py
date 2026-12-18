"""Subsequent assignments. Keep historical replication and new composition separate."""
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from task_families.uart_spool_v1.generate import TASKS,generate
from .design import blocks
from .intervention import api,arm,require

SMALL_CAP=(
    'apb_register_r1_mixed_four_wait3_v1',
    'apb_register_r1_rw_pair_wait1_v1',
    'apb_register_r2_bit_w1c_wait3_v1',
    'a2p_r1_top_word_v1',
)


def composition():
    with TemporaryDirectory() as tmp:
        for c in TASKS:
            meta=generate(c,Path(tmp)/c.key)
            identity=dict(task=c.key,spec=meta['spec'],initial=meta['initial'],file='queue.sv',
                          sender=meta['sender'],contract='uart-spool-v1')
            yield dict(identity,condition=api.digest(identity))


def assignment(cohort,history):
    if cohort=='spool':
        tasks=list(composition())
        return [dict(task=r['task'],condition=r['condition'],trial=f'spool-{i:02d}-{j:02d}',
                     arm=a,limits=asdict(arm(4,a)))
                for i,pair in enumerate(('BD','CA','DC','AB')) for j,a in enumerate(pair)
                for r in [tasks[j]]]
    require(cohort=='block2','Unregistered assignment')
    return blocks(history,SMALL_CAP,121828,cohort)
