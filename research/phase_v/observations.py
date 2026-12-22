"""Recheck a complete research cohort, including public/terminal disagreements."""
from contextlib import nullcontext
from collections import Counter
from research.phase_iv6 import baseline,stability
from research.phase_iv6.coverage import read,digest,require
from . import extension,posted_review,edge_review,interruptions,property_review,slot_cases,research,history


def collect(bank,repeats,folder,index,pin,seen,versions,*,partial=False):
    from . import capture_review,checksum_review
    require(digest(index)==pin,'Unexpected batch order')
    rows,batches = [],[]
    refs = list(read(index))
    blocks = list(research.blocks(bank,repeats or 1))
    if partial:
        # A resource stop can close after any sealed block of the third wave.
        # No holes, substitutions or newly randomized order are allowed.
        full = list(research.blocks(bank,3))
        require(repeats==2 and len(blocks)<len(refs)<len(full),'Expected two waves and a partial third')
        blocks = full[:len(refs)]
    extended = repeats==3 and len(refs)==len(blocks)+1
    if extended:
        blocks.append(extension.fourth(bank))
    if repeats==0:
        require(0<len(refs)<len(blocks),'Expected a partial first replication')
        blocks = blocks[:len(refs)]
    for (name,pairs),ref in zip(blocks,refs,strict=True):
        require(ref['batch']==name,'Unrecognized batch')
        docs = list(read(folder/name/'records.jsonl'))
        rules = {'frames':checksum_review,'media':capture_review,'reset':posted_review,'properties':property_review,'slots':slot_cases,'supervisors':edge_review}.get(bank.stem)
        if bank.stem=='alarm':
            from . import alarm_disagreement as rules
        sources = [(doc['slot'],doc.get('submission','')) for doc in docs]
        with rules.review(sources) if rules else nullcontext():
            check = interruptions if any(d["schema"]==interruptions.SCHEMA for d in docs) else baseline
            batch,counts = check.verify_batch(folder,ref,pairs,seen)
        batches.append(dict(batch=name,**counts))
        for r,doc in zip(batch,docs,strict=True):
            trial = r['trial']
            require(trial not in versions and (r['reviewed'] or r['interrupted']) and (not r['public_gap'] or rules),
                    'Unresolved or duplicate trial')
            if r['public_gap']:
                require(doc['audit']['reward']==0,'Wrong terminal outcome')
                r = dict(r,witness=rules.evidence(doc['slot'],doc['submission']))
            versions[trial] = history.edits(doc)
            rows.append(dict(r,window=name,arm=doc['slot']['arm'],
                             parent_trial=doc['slot'].get('parent_trial')))
    expected = Counter(item['config'] for name,pairs in blocks for item,slot in pairs)
    require(Counter(r['config'] for r in rows)==expected,'Substituted replicate')
    if repeats and not partial:
        if extended:
            extension.verify(bank,rows)
        extra = len(blocks[-1][1]) if extended else 0
        expected_counts = {repeats:len(list(bank.catalog()))-extra}
        if extended:
            expected_counts[4] = extra
        require(stability.repeats(rows)['starts']==expected_counts,
                'Missing a replicate')
    return rows,batches
