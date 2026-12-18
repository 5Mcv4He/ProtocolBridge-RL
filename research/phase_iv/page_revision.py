"""Rebind all discovery-controller starts to the checked external CRC return path."""
from . import page_path as path
from .audio_suite import require,fingerprint,v
from .audio_wire import ROOT


def spec(p,origin):
    return p.spec(origin)+"""
Additional integration requirement: crc_in must not depend combinationally
on the current crc_next, even when the value of crc_in is unspecified.
The receiver must still use the external CRC engine as specified. The
testbench varies its return value off-clock, then applies the engine result
before the rising edge. An observed dependency fails the check.
"""


def allocation():
    tag = v.api.digest(path.Grader.identity())
    gate = v.sha(ROOT/'page-return-gate.json')
    for n in (2,4):
        for old in path.a.allocation(n):
            p = path.a.inventory()[old['task']]
            fields = dict(task=p.name,kind='page_acyclic',origin=old['origin'],
                          initial=old['initial'],spec=fingerprint(spec(p,old['origin'])),
                          verifier=tag,bank=gate,parent_condition=old['condition'])
            yield dict(fields,condition=v.api.digest(fields),arm=old['arm'],limits=old['limits'],
                       trial=old['trial'].replace('page-','page-revised-'),feedback='category')


def materialize(slot,root,prefix=None):
    require(slot in allocation(),'Unknown discovery profile')
    p = path.a.inventory()[slot['task']]
    k = slot['origin']
    files = {}
    root.mkdir(exist_ok=True,parents=True)
    for name,text in [('spec.md',spec(p,k)),('target.sv',p.program(k))]:
        dest = root/name
        if not dest.exists():
            dest.write_bytes(text.encode())
        require(dest.read_bytes()==text.encode(),'Discovery input changed')
        files[name] = dest
    return dict(task_id=p.name,deliverable='target.sv'),files,path.Grader(p,prefix),path.Grader.replay


def panel():
    """A small stratified calibration on full and combined-defect modules."""
    from random import Random
    groups = {}
    for s in allocation():
        if s['arm']=='T4' and s['origin'] in ('design','dual'):
            groups.setdefault(s['task'],[]).append(s)
    rng = Random(18615)
    for name in rng.sample(sorted(groups),len(groups)):
        pair = groups[name]
        require({s['origin'] for s in pair}=={'design','dual'},'Missing matched start')
        yield from rng.sample(pair,2)
