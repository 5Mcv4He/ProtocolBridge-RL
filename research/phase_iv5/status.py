"""Replicate the workspace feedback contrast on identical complete and partial starts."""
from random import Random
from . import matched, width
from .matched import require


def panel(name):
    require(name in ('workspace','reserve'),'Unknown status cohort')
    reserve = name=='reserve'
    rng = Random(4519+reserve)
    starts = list(matched.panel('seed',[7] if reserve else [3,5],1,457))
    if not reserve:
        starts.extend(width.allocate('seed',['design','scaffold','read_lane','compound'],1,457))
    for i in range(3):
        for s in rng.sample(starts,len(starts)):
            for show in rng.sample([False,True],2):
                trial = f"{name}-{i}-{s['task']}-{s['origin']}-{int(show)}"
                yield dict(s,trial=trial,limits=dict(s['limits'],actions=16,requests=16,status=show))


def materialize(s,root,prefix=None):
    builder = width if s['kind']=='byte_walk' else matched
    return builder.materialize(s,root,prefix)
