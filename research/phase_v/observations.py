"""Recheck a complete research cohort, including public/terminal disagreements."""
from contextlib import nullcontext
from collections import Counter
from research.phase_iv6 import baseline,stability
from research.phase_iv6.coverage import read,digest,require
from . import property_review,research,history


def collect(bank,repeats,folder,index,pin,seen,versions):
    require(digest(index)==pin,'Unexpected batch order')
    rows,batches = [],[]
    refs = list(read(index))
    blocks = list(research.blocks(bank,repeats or 1))
    if repeats==0:
        require(0<len(refs)<len(blocks),'Expected a partial first replication')
        blocks = blocks[:len(refs)]
    for (name,pairs),ref in zip(blocks,refs,strict=True):
        require(ref['batch']==name,'Unrecognized batch')
        docs = list(read(folder/name/'records.jsonl'))
        rules = bank.stem=='properties'
        sources = [(doc['slot'],doc.get('submission','')) for doc in docs]
        with property_review.review(sources) if rules else nullcontext():
            batch,counts = baseline.verify_batch(folder,ref,pairs,seen)
        batches.append(dict(batch=name,**counts))
        for r,doc in zip(batch,docs,strict=True):
            trial = r['trial']
            require(trial not in versions and r['reviewed'] and (not r['public_gap'] or rules),
                    'Unresolved or duplicate trial')
            if r['public_gap']:
                require(doc['audit']['reward']==0,'Wrong terminal outcome')
                r = dict(r,witness=property_review.evidence(doc['slot'],doc['submission']))
            versions[trial] = history.edits(doc)
            rows.append(dict(r,window=name,arm=doc['slot']['arm'],
                             parent_trial=doc['slot'].get('parent_trial')))
    expected = Counter(item['config'] for name,pairs in blocks for item,slot in pairs)
    require(Counter(r['config'] for r in rows)==expected,'Substituted replicate')
    if repeats:
        require(stability.repeats(rows)['starts']=={repeats:len(list(bank.catalog()))},
                'Missing a replicate')
    return rows,batches
