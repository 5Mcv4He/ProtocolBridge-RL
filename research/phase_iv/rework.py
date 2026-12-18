"""Derive new repairs from bound, actually submitted functional failures."""
from dataclasses import asdict
from functools import lru_cache
from random import Random
import json

from . import budget, diagnosis, edge, audio_delta as bits
from .audio_suite import fingerprint, require, v

ROOT = budget.ROOT


def parent(study):
    suite,_ = budget.STUDIES[study]
    return suite


@lru_cache(maxsize=4)
def failures(study):
    return {r['trial']:(r,d) for r,d in budget.records(study)
            if r['reward']==0 and r['category']=='transition_mismatch'}


def identify(study,r,d):
    suite = parent(study)
    p = suite.inventory()[r['task']]
    source = d['submission']
    spec = p.spec() if r['family']=='stereo_mailbox' else p.spec('repair')
    require(fingerprint(source)==r['source'] and d['slot']['verifier']==v.api.digest(suite.check.identity())
            and d['slot']['spec']==r['spec'],'Unbound parent')
    fields = dict(task=p.name,kind=r['family'],origin='model_failure',initial=r['source'],
                  verifier=d['slot']['verifier'],bank=d['slot']['bank'],spec=fingerprint(spec),
                  parent_trial=r['trial'],parent_study=study,parent_condition=r['condition'])
    return dict(fields,condition=v.api.digest(fields)),source,spec


def materialize(slot,root,prefix=None):
    study = slot['parent_study']
    r,d = failures(study)[slot['parent_trial']]
    base,text,spec = identify(study,r,d)
    require(base.items()<=slot.items(),'Changed repair')
    name = d['task']['deliverable']
    root.mkdir(exist_ok=True,parents=True)
    files = {}
    for k,data in [('spec.md',spec),(name,text)]:
        f = root/k
        if not f.exists():
            f.write_bytes(data.encode())
        require(f.read_bytes()==data.encode(),'Changed workspace')
        files[k] = f
    suite = parent(study)
    grader = suite.check.Grader(suite.inventory()[r['task']],prefix)
    return d['task'],files,grader,suite.check.Grader.replay


def key(p,kind,text,prefix):
    if kind=='stereo_mailbox':
        state = bits.behavior(text)
        return None if state==bits.goal(p) else bits.signature(state)
    z = edge.capture(kind,p,text,prefix)
    if z=='timeout':
        return None
    require(isinstance(z,edge.Stream),'Unresolved original')
    return z.signature if z.wrong else None


def cases(study,prefix):
    """First in the frozen study order for each task and public behavior."""
    seen = {}
    for r,d in failures(study).values():
        item,text,_ = identify(study,r,d)
        p = parent(study).inventory()[item['task']]
        sig = key(p,item['kind'],text,prefix)
        uid = item['task'],sig
        chosen = None if sig is None else seen.setdefault(uid,item['condition'])
        yield dict(**item,public_behavior=sig,representative=chosen)


def validate(study,registry):
    seen = {}
    for row,(r,d) in zip(registry,failures(study).values(),strict=True):
        item,_,_ = identify(study,r,d)
        sig = row['public_behavior']
        uid = item['task'],sig
        chosen = None if sig is None else seen.setdefault(uid,item['condition'])
        require(item.items()<=row.items() and chosen==row['representative'],'Broken linkage')
        if chosen==item['condition']:
            require(row['qualification']['rewards']==[0,0,1,1]
                    and len(row['qualification']['receipts'])==4,'Missing controls')
            yield item


def allocation(study,registry,seed,blocks=1):
    base = list(validate(study,registry))
    rng = Random(seed)
    for b in range(blocks):
        cases_in_block = base.copy()
        rng.shuffle(cases_in_block)
        for i,z in enumerate(cases_in_block):
            arms = list(diagnosis.ARMS)
            rng.shuffle(arms)
            for arm in arms:
                yield dict(**z,arm=arm,feedback=diagnosis.ARMS[arm],block=b,
                           limits=asdict(v.Limits(4,arm=='D',public_compiles=10)),
                           trial=f"{study.split('-')[0]}-retry-{b}-{i:03d}-{arm}")
