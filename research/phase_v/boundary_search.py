"""Reproduce real development faults on every permitted program before scoring a search."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from functools import lru_cache
from types import SimpleNamespace
import json

from research.phase_iv6.coverage import freeze,require
from task_families.framed_capture import boundary_search as design
from task_families.framed_capture.search_grade import Grade
from . import channel_repairs, semantics, preservation
from .channel_change import sim, fingerprint


def fixtures():
    seen = set()
    for row,bank,d,text in channel_repairs.tasks():
        t = row['trial']
        bug = 'owner' if t[6:] in channel_repairs.OWNERS else 'count'
        yield d,t,text,bug
        yield d,t+'-edit',channel_repairs.edit(t,text),None
        if d.name not in seen:
            seen.add(d.name)
            for legal in bank.engine.design.LEGAL:
                yield d,legal,d.source(legal),None


def material(d,bug):
    require(d.mode.startswith('direct_'),'Needs same-edge sampling')
    words = list(design.programs())
    ticks = [x for w in words for x in design.stream(w)]
    outputs = [x for w in words for x in design.pins(w)]
    compare = [x for w in words for x in design.pins(w,bug)]
    io = d
    if d.observer:
        io = SimpleNamespace(inputs=d.inputs+d.outputs,outputs=[(1,'bad')],observer=False)
        ticks = [x+y for x,y in zip(ticks,outputs,strict=True)]
        compare = [(int(x!=y),) for x,y in zip(outputs,compare,strict=True)]
    return sim.pack(io,ticks,compare,1)


def generate():
    for d,k,text,bug in fixtures():
        # Require the complete trace of the faulty receiver, not just its first error.
        mat = sim.edge_audit.separate(material(d,bug))
        rtl = sim.ports.strip_comments(text)
        info = dict(task=d.name,control=k,source=fingerprint(rtl),artifact=fingerprint(text),
                    length=mat[2],bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),fault=bug,
                    expect=dict(status='pass',observations=mat[2]))
        yield info,mat,rtl


@lru_cache(maxsize=1)
def examples():
    return tuple(generate())


def verify(info,result):
    require(sim.observation(result)==info['expect'],'Wrong receiver trace')


def exercise(prefix):
    owners = [w for w in design.programs() for _ in design.stream(w)]
    for info,mat,src in examples():
        result = sim.challenge.simulate(prefix,mat,src)
        verify(info,result)
        d = channel_repairs.targets()[info['task']][1]
        observed = preservation.outcomes(prefix,material(d,None),src)
        bad = {owners[i] for i in observed}
        require(bad=={w for w in design.programs() if info['fault'] in design.hits(w)},
                'Real failure set disagrees with stimulus classifier')
        yield dict(info,**result,wrong_ticks=len(observed),hits=len(bad),signature=semantics.key(sorted(bad)))


def audit(opened,industrial,prefix=None,replay=False):
    from research.phase_iv6.coverage import read
    rows = list(read(opened))
    if replay:
        for a,b in zip(rows,exercise(prefix),strict=True):
            for key in ('compile_s','simulation_s'):
                require(a.pop(key)>0 and b.pop(key)>0,'Invalid timing')
            require(a==b,'Recomputed program signature differs')
    for (info,_,_),a,b in zip(examples(),rows,read(industrial),strict=True):
        for result in (a,b):
            require(info.items()<=result.items(),'Unbound search evidence')
            verify(info,result)
        require(all(b[k+'_exit']==0 and b[k+'_seconds']>0 for k in ('compile','run')),
                'Incomplete industrial run')


def controls():
    for job in design.objects():
        counts = Counter()
        accepted = []
        for w in design.programs():
            reward,category = design.evaluate(job,json.dumps(w))
            counts[category]+=1
            if reward==1:
                accepted.append(w)
        require(tuple(accepted)==job.solutions(),'Invalid search grade')
        yield dict(task=job.name,counts=counts,minimum=sum(accepted[0][1:]),
                   optimal=semantics.key(accepted),programs=sum(counts.values()))


def measure(prefix):
    from . import diagnostic, public_probe, response_selection
    entries = diagnostic.register(search=True)
    library = {j:json.dumps(j.solutions()[0])+'\n' for j in design.objects()}
    ordered = sorted(library.values(),key=public_probe.pin)
    for entry in entries.values():
        yield response_selection.attempt(entry,prefix,False,choices=ordered,
                                         accepted={public_probe.pin(library[entry[-1]])})


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=['open','choices','controls'])
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path)
    a = cli.parse_args()
    print(freeze(a.out,controls() if a.action=='controls' else
                 (exercise if a.action=='open' else measure)(a.prefix)))
