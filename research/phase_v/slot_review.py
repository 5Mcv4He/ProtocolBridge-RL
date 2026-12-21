"""Resolve a sampled public pass using the identical delivery and a reset witness."""
from contextlib import contextmanager
from pathlib import Path

from research.phase_ii.audit import behavior,require,fingerprint
from research.phase_iii import exchange
from research.phase_iv6.coverage import read,digest
from task_families.clocked_services.score import pack
from .channels import v
from .slots import Grade,design
from .property_review import _LOCK
from .submission_audit import observation,challenge

TRIAL = 'slots-round1-043'
SHA = 'f83fa6958a5fc876cf312ea51daa7ac8a418732aac8f6094f07b76e5965df6a3'
PANEL = Path(__file__).resolve().parents[2]/'experiments/phase-v/slot-witness.jsonl'
PIN = '6fc0815aafb32c47c4db02b337789ecb48e0e490f2e6d83455a9eda91e95fafb'


def evidence(slot,source,prefix=None,replay=False):
    require(slot['trial']==TRIAL and fingerprint(source)==SHA and digest(PANEL)==PIN,
            'Unreviewed disagreement')
    c, = (x for x in design.objects() if x.name==slot['task'])
    require(c.observer and slot['spec']==fingerprint(c.spec()) and
            slot['verifier']==v.api.digest(Grade.identity()),'Changed slot contract')
    corrected = source.replace('orphan_p = beat','orphan_p = !rst && beat')
    seq = [(1,0,0,0,0,1,0,0)]*32
    witness = pack(c,seq,[(0,0,0,0,0)]*32,704)
    public,terminal = (Grade.steps.material(c,role) for role in ('public','terminal'))
    cases = [('public',source,public,None),('terminal',source,terminal,14),
             ('witness',source,witness,0),('corrected',corrected,witness,None),
             ('corrected_terminal',corrected,terminal,None)]
    for (k,text,m,index),row in zip(cases,read(PANEL),strict=True):
        result = (dict(status='pass',observations=m[2]) if index is None else
                  dict(status='counterexample',index=index,actual='1',expected='0',check='pins'))
        require(row['source']==fingerprint(text) and row['control']==k and
                row['delivery']==SHA and row['bench']==fingerprint(m[0]) and
                row['vectors']==fingerprint(m[1]) and row['length']==m[2] and
                row['compile_exit']==row['run_exit']==0 and
                observation(row['opened'])==observation(row)==result,'Wrong reset evidence')
        if replay:
            require(observation(challenge.simulate(prefix,m,text))==result,'Fresh replay drift')
    return dict(trial=TRIAL,source=SHA,reset=seq[0],expected_bad=0,actual_bad=1,panel=PIN)


@contextmanager
def review(pairs):
    with _LOCK:
        previous = exchange.behavior
        def checked(events,initial,submitted,reward):
            try:
                return behavior(events,initial,submitted,reward)
            except ValueError as exc:
                if str(exc)!='Investigate same-byte disagreement':
                    raise
                h = events[-1]['version']
                require(submitted and reward==0 and h==SHA and
                        {e['status'] for e in events if e.get('status') in ('PASS','FAIL')
                         and e['version']==h}=={'PASS'},'Other conflict')
                slot,src = next(((s,t) for s,t in pairs if s['initial']==initial and
                                 s['trial']==TRIAL and fingerprint(t)==h),(None,None))
                require(slot is not None,'Unknown trial')
                evidence(slot,src)
                return behavior(events,initial,submitted,None)
        try:
            exchange.behavior = checked
            yield
        finally:
            exchange.behavior = previous
