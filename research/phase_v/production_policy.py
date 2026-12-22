"""Measure an optimistic, in-panel answer dictionary through the real public interface."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import freeze,require
from . import production_audit as audit
from .channels import v


def dictionary(labels):
    masks = {}
    for i,words in enumerate(labels):
        for word in sorted(words):
            masks[word] = masks.get(word,0)|(1<<i)
    # For equal-size unions prefer the most coverage at the previous test.
    candidates = {}
    for word in sorted(masks):
        candidates.setdefault(masks[word],word)
    pool = {0:((),())}
    for _ in range(4):
        more = {}
        for prior,(counts,words) in pool.items():
            for mask,word in candidates.items():
                union = prior|mask
                if union==prior:
                    continue
                value = ((union.bit_count(),)+counts,words+(word,))
                more[union] = max(more.get(union,value),value)
        pool = more
    return max(pool.values())


def apply(handle,filename,words):
    # Both reads are mandatory; neither returned file enters the policy.
    handle(dict(tool='read',file='spec.md'))
    handle(dict(tool='read',file=filename))
    for i,word in enumerate(words):
        require(handle(dict(tool='edit',content=word))['status']=='EDITED','Edit refused')
        if i==3:
            break
        result = handle(dict(tool='test'))
        require(result['status'] in ('PASS','FAIL'),'Unknown test result')
        if result['status']=='PASS':
            break
    require(handle(dict(tool='submit'))['status']=='SUBMITTED','Submit refused')
    return i+1


def run(prefix):
    for bank in (audit.PROGRAM,audit.RETEST):
        inputs = [(slot,p) for _,slot,p in bank.catalog() if slot['origin']=='blank']
        for family in sorted({p.family for _,p in inputs}):
            group = [(s,p) for s,p in inputs if p.family==family]
            labels = [audit.accepted(p) for _,p in group]
            bound,words = dictionary(labels)
            reached = Counter()
            for slot,p in group:
                with TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    meta,files,g,_ = bank.bind(slot,root/'start',prefix)
                    env = v.start(root,meta,files,g.grade,v.Limits(**slot['limits']))
                    n = apply(env.handle,bank.filename,words)
                    result = env.finalize(True)
                    require(result['reward'] in (0,1) and env.tests==min(n,3) and
                            result['source_sha256']==audit.programs.fingerprint(words[n-1]),
                            'Unexpected public session')
                    reached[n] += result['reward']
                    yield dict(panel=bank.stem,task=p.name,condition=slot['condition'],
                               policy='panel-dictionary-v1',dictionary=audit.s.key(words),
                               index=n,tests=env.tests,source=result['source_sha256'],
                               reward=result['reward'])
            require(list(reversed(bound))==[sum(reached[i] for i in range(1,k+1)) for k in range(1,5)]
                    and bound[0]==audit.ceiling(labels,4),'Observed blind policy differs')


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    print(freeze(args.out,list(run(args.prefix))))
