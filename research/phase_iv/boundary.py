"""Versioned display evaluation. Retain all old checks; change the grade binding."""
from pathlib import Path
from types import SimpleNamespace
from task_families.display_monitor import transition
from . import pixel_suite
from .audio_suite import v,require,fingerprint

inventory,c = pixel_suite.inventory,pixel_suite.c


class Grader(pixel_suite.check.Grader):
    method = 'display-monitor-2'
    steps = transition

    @classmethod
    def identity(cls):
        catalog = pixel_suite.check.identity().copy()
        for path in (Path(__file__),Path(transition.__file__)):
            catalog[str(path.relative_to(Path(__file__).parents[2]))] = v.sha(path)
        return catalog


check = SimpleNamespace(steps=transition,Grader=Grader,identity=Grader.identity,
                        policy=Grader.policy,ports=pixel_suite.check.ports)


def revised(s):
    old = pixel_suite.describe(inventory()[s['task']],s['origin'])
    require(old.items()<=s.items(),'Changed start')
    return dict(s,kind='display_boundary',verifier=v.api.digest(Grader.identity()),
                condition=v.api.digest([old['condition'],Grader.identity()]),
                previous=old['condition'])


def materialize(slot,root,prefix=None):
    p = inventory()[slot['task']]
    old = pixel_suite.describe(p,slot['origin'])
    require(revised(old).items()<=slot.items(),'Wrong revision')
    m,files,_,_ = pixel_suite.materialize(old,root,prefix)
    return m,files,Grader(p,prefix),Grader.replay


def mutant(p):
    good = p.program('parallel')
    require(p.adaptive and good.count('w ? 24')==1,'Wrong lane selector')
    return good.replace('w ? 24','(first ? wide : w) ? 24')


def historical():
    import json
    for label in ('pixel-budget','pixel-repair'):
        path = pixel_suite.pixel_wire.ROOT/(label+'.jsonl')
        require(v.sha(path)==v.read(path.with_suffix('.json'))['records'],'Changed history')
        for d in map(json.loads,path.read_text().splitlines()):
            if d['audit']['reward']==1:
                require(fingerprint(d['submission'])==d['audit']['source'],'Unknown revision')
                yield d


def allocation():
    for tests in (2,4):
        for slot in pixel_suite.allocation(tests):
            yield dict(revised(slot),trial='revised-'+slot['trial'])
