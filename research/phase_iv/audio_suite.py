"""Deterministic stereo front-end starts and reference binding for operators."""
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

from research.phase_iii.exchange import v,require,fingerprint
from . import audio_wire
from task_families.stereo_ingress import contract as c, check


@lru_cache(maxsize=1)
def inventory():
    return {p.name:p for p in c.ports()}


def describe(p,defect):
    require(defect in c.FAULTS,'Unknown start')
    data = dict(task=p.name,kind='stereo_mailbox',spec=fingerprint(p.spec()),
                initial=fingerprint(c.program(p,defect)),verifier=v.api.digest(check.identity()),
                bank=v.sha(audio_wire.ROOT/'audio.json'),origin=defect)
    return dict(data,condition=v.api.digest(data))


def allocation(tests=4):
    for j in range(5):
        for i,p in enumerate(inventory().values()):
            s = describe(p,c.FAULTS[(i+j)%5])
            yield dict(**s,trial=f'stereo-{tests}-{j}-{i:02d}',feedback='category',
                       limits=asdict(v.Limits(tests,False)),arm=f'T{tests}')


def materialize(slot,root,prefix=None):
    p = inventory()[slot['task']]
    expected = describe(p,slot['origin'])
    require(expected.items()<=slot.items(),'Stale source')
    root.mkdir(parents=True,exist_ok=True)
    files = {k:root/k for k in ('spec.md','policy.sv')}
    for key,text in [('spec.md',p.spec()),('policy.sv',c.program(p,slot['origin']))]:
        if not files[key].exists():
            files[key].write_bytes(text.encode())
        require(files[key].read_bytes()==text.encode(),'Changed public material')
    return dict(task_id=p.name,deliverable='policy.sv'),files,check.Grader(p,prefix),check.Grader.replay


def commercial():
    for i,p in enumerate(inventory().values()):
        labels = [c.LEGAL[i%2], c.FAULTS[i%4]]
        if i in (0,6):
            labels.append(c.LEGAL[1-i%2])
        for label in labels:
            trees = check.parse(c.program(p,label).encode())
            yield p,label,trees
