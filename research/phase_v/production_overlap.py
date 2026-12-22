"""Audit interchangeable accepted answers and common drafts against the released historical inputs."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from itertools import combinations
import json
from pathlib import Path

from research.phase_iv6.coverage import require,freeze
from . import containment,consume,diversity,production_audit as audit,semantics as s
from .snapshots import BOUNDARIES as V


def canonical(text):
    if len(text)>512 or not text.isascii():
        return None
    try:
        obj = json.loads(text)
    except (ValueError,RecursionError):
        return None
    return audit.programs.design.encode(obj) if type(obj)==list else None


def collisions(labels):
    counts = Counter()
    for a,b in combinations(labels,2):
        counts['pairs'] += 1
        counts['shared'] += bool(a&b)
        counts['identical'] += a==b
        counts['same_representative'] += min(a)==min(b)
    return dict(counts)


def review(ids,codec):
    base = containment.metadata(V)
    known = {r['trial']:r for r in consume.authenticated(ids,base['identities'])}
    encode = s.chatml(codec)
    cases = list(audit.roster())
    sets = {p.name:audit.accepted(p) for _,p,_,_ in cases}
    targets = set.union(*sets.values())
    tokens = set()
    inputs = defaultdict(set)
    chosen = set()
    for meta,p,_,_ in cases:
        start = p.source(meta['start'])
        for text in sorted(sets[p.name]):
            chat = audit.messages(p.spec(),meta['file'],start,text)
            sample = s.identify(meta,chat,encode)
            tokens.add(sample['label'])
            if text==min(sets[p.name]):
                chosen.add(sample['label'])
                for k in (*diversity.INPUTS,'initial','spec'):
                    inputs[k].add(sample[k])
    hits = {k:Counter(r['file'] for r in known.values() if r[k] in values)
            for k,values in inputs.items()}
    linked = {r['joint'] for r in known.values() if r['initial'] in inputs['initial']}
    scope = dict(V.validate()[0]['scope'],manifest=V.manifest,
                 formal_index=containment.release.FORMAL.relative_to(containment.release.DATA),
                 extra_index=containment.release.EXTRA.relative_to(containment.release.DATA))
    counts = Counter()
    history = set()
    for _,doc in diversity.documents(containment.release.DATA,scope):
        trial = doc['slot']['trial']
        r = known[trial]
        require(trial not in history and s.key(doc['initial'][r['file']])==r['initial'],'Input mismatch')
        history.add(trial)
        counts['linked_to_common_start'] += r['joint'] in linked
        counts['review_candidates_linked'] += bool(r['joint'] in linked and r['eligibility']
                                                   and not r['panel_collision'])
        counts['matches_token_label'] += r.get('label') in tokens
        versions = [x['action']['content'] for x in doc['trace']
                    if x['executed'] and x['action']['tool']=='edit']
        counts['edits'] += len(versions)
        counts['matching_edits'] += sum(canonical(x) in targets for x in versions)
        if 'submission' in doc:
            counts['submitted'] += 1
            counts['matching_submissions'] += canonical(doc['submission']) in targets
    require(history==known.keys(),'Incomplete historical coverage')
    return dict(root=V.current,identities=base['identities'],trials=len(history),hits=hits,
                same_draft_groups=len(linked),history=counts,contracts=len(sets),
                canonical_targets=len(targets),labels=len(tokens),representative_labels=len(chosen),
                overlap=collisions(sets.values()),tokenizer=s.VOCAB,template=s.TEMPLATE)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    for name in ('identities','codec','out'):
        cli.add_argument(name,type=Path)
    args = cli.parse_args()
    print(freeze(args.out,[review(args.identities,args.codec)]))
