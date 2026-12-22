"""Reapply generated public diagnostic programs to all Standard response endpoint submissions."""
from argparse import ArgumentParser
from functools import lru_cache
from pathlib import Path

from research.phase_ii.audit import fingerprint, require
from research.phase_iv6.coverage import freeze
from verification_components.rtl_interface_v1 import ports
from . import preservation, replay, suite, workbench
from .response_gate import design, search, base


@lru_cache(None)
def grouped(family):
    sets = {p.goal+('_overlap' if p.overlap else ''):set(search.solutions(p))
            for p in design.objects() if p.base == family}
    words = [word for word, _, _ in search.programs(family)]
    return words, sets


@lru_cache(None)
def programs(device):
    words, sets = grouped(device.family)
    cycles, outputs, spans = [], [], {}
    for w in words:
        seq, expected = design.observe(device.family, w)
        start = len(cycles)
        spans[w] = start
        cycles.extend(seq)
        outputs.extend(expected[design.devices(device.family).index(device)])
    mat = base.packer.pack(device,cycles,outputs,1)
    return mat, spans, sets


def summary(bad, spans, sets):
    first = {word:next((n for n in range(1,len(word)+2) if offset+n in bad), None)
             for word, offset in spans.items()}
    keys = {w for w,i in first.items() if i is not None}
    witness = min(keys,key=lambda w:(len(w),w),default=None)
    return dict(reset_differences=sum(x in bad for x in spans.values()),
                programs=len(spans), active_differences=len(keys),
                affected_optima={k:len(v & keys) for k,v in sets.items()},
                shortest=list(witness) if witness else None,
                sample=first[witness] if witness else None)


def panel(prefix):
    items = {s['trial']:i for i,s in suite.schedule(suite.roster())
             if i.get('bank')=='slots' and i['activity']!='scoreboard'}
    for doc in replay.documents():
        trial = doc['slot']['trial']
        if trial not in items:
            continue
        item = items.pop(trial)
        device, = (d for d in design.design.objects() if d.name==doc['slot']['task'])
        require(not device.observer and doc['slot']==dict(item['slot'],trial=trial),'Invalid member')
        result = dict(trial=trial,task=device.name,origin=item['origin'],reward=doc['audit']['reward'],
                      submitted=doc['audit']['submitted'])
        if not result['submitted']:
            yield result
            continue
        raw = doc['submission']
        grade = workbench.BANKS['slots'].engine.Grade(device,prefix)
        require(not grade.policy(raw) and suite.v.api.digest(grade.files)==doc['slot']['verifier']
                and fingerprint(raw)==doc['audit']['source'],'Unrecognized submission')
        mat, spans, sets = programs(device)
        bad = preservation.outcomes(prefix,mat,ports.strip_comments(raw))
        require(not bad or result['reward']!=1, 'Reopen grading review before admission')
        yield dict(result,source=fingerprint(raw),vectors=fingerprint(mat[1]),samples=mat[2],
                   **summary(bad,spans,sets))
    require(not items,'Incomplete transfer')


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    print(freeze(args.out,list(panel(args.prefix))))
