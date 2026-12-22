"""Measure which complete input programs reveal each real bug, before and after a local edit."""
from argparse import ArgumentParser
from pathlib import Path
from types import SimpleNamespace

from research.phase_iv6.coverage import freeze,require
from . import channel_change as gate, channel_repairs, preservation, semantics, stereo_gate

design = stereo_gate.design


def corpus(d):
    scheduled = list(design.programs())
    for w in scheduled:
        seq,streams = design.observe(w)
        index, = [i for i,t in enumerate(design.DEVICES) if t.mode==d.mode]
        yield list(zip(seq,streams[index],strict=True))
    for args in gate.schedules():
        yield list(gate.arithmetic(d,*args))


def compare(d,original,edited,prefix):
    chunks = list(corpus(d))
    ticks,outputs = map(list,zip(*(item for seq in chunks for item in seq)))
    io = d
    if d.observer:
        io = SimpleNamespace(inputs=d.inputs+d.outputs,outputs=[(1,'bad')],observer=False)
        ticks = [x+y for x,y in zip(ticks,outputs,strict=True)]
        outputs = [(0,)]*len(ticks)
    mat = gate.sim.pack(io,ticks,outputs,1)
    owners = [j for j,seq in enumerate(chunks) for _ in seq]
    def sample(text):
        return preservation.outcomes(prefix,mat,gate.sim.ports.strip_comments(text))
    before,after = sample(original),sample(edited)
    metric = preservation.compare(len(ticks),before,after)
    fails = {owners[i] for i in before}
    accepted = {j:design.arithmetic(w).name for j,w in enumerate(design.programs())
                if design.arithmetic(w) and w in design.solutions(design.arithmetic(w))}
    return dict(metric,wrong_programs=sorted(fails),corrected_programs=sorted(fails-{owners[i] for i in after}),
                fault_profile=semantics.key(sorted(fails)),positions=semantics.key(sorted(before)),
                optimal_hits={job.name:sum(i in fails and k==job.name for i,k in accepted.items())
                              for job in design.objects()})


def measure(prefix):
    for meta,_,d,src in channel_repairs.tasks():
        t = meta['trial']
        edited = channel_repairs.edit(t,src)
        yield dict(trial=t,task=d.name,problem=meta['problem'],source=meta['starter'],
                   edited=gate.fingerprint(edited),observer=d.observer,
                   intervention='owner' if t.removeprefix('media-') in channel_repairs.OWNERS else 'count',
                   **compare(d,src,edited,prefix))


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    a = cli.parse_args()
    print(freeze(a.out,measure(a.prefix)))
