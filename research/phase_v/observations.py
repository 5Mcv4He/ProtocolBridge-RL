"""Bind every request to a planned trial, including the VCS-confirmed public gap."""
from contextlib import contextmanager
from pathlib import Path

from research.phase_iii import exchange
from research.phase_iv6 import baseline,stability
from research.phase_iv6.coverage import read,digest,require
from . import collision,research,history


@contextmanager
def reviewed(cells,folder):
    # Single-process offline reader. The scoring and action paths remain intact.
    previous = exchange.behavior
    try:
        for item,slot in cells:
            if slot['trial']==collision.TRIAL:
                doc, = (r for r in read(folder/'records.jsonl') if r['slot']==slot)
                require(doc['submission']==collision.SOURCE and doc['audit']['reward']==0 and
                        doc['audit']['source']==collision.SHA and
                        doc['slot']['task']=='apb-register-contract-v1_write_collision_property_v1',
                        'Unexpected public gap')
                collision.confirmation()
                exchange.behavior = collision.reviewed
        yield
    finally:
        exchange.behavior = previous


def collect(bank,repeats,folder,index,pin,seen,versions):
    require(digest(index)==pin,'Unexpected batch order')
    rows,batches = [],[]
    for (name,pairs),ref in zip(research.blocks(bank,repeats),read(index),strict=True):
        require(ref['batch']==name,'Unrecognized batch')
        with reviewed(pairs,folder/name):
            batch,counts = baseline.verify_batch(folder,ref,pairs,seen)
        batches.append(dict(batch=name,**counts))
        for r,doc in zip(batch,read(folder/name/'records.jsonl'),strict=True):
            trial = r['trial']
            require(trial not in versions and r['reviewed'] and r['public_gap']==(trial==collision.TRIAL),
                    'Unresolved or duplicate trial')
            versions[trial] = history.edits(doc)
            rows.append(dict(r,window=name,arm=doc['slot']['arm'],
                             parent_trial=doc['slot'].get('parent_trial')))
    require(stability.repeats(rows)['starts']=={repeats:len(list(bank.catalog()))},
            'Missing a replicate')
    return rows,batches
