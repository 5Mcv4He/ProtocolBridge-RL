"""Verify a posted checker that asserts ready in an access cancelled by reset."""
from pathlib import Path
from .channels import v
from task_families.clocked_services import design,score
from types import SimpleNamespace
from .reset_pairs import Grade
from .submission_audit import observation,challenge
from .property_review import _LOCK
from research.phase_ii.audit import behavior,fingerprint,require
from research.phase_iii import exchange
from research.phase_iv6.coverage import read,digest
from task_families.clocked_services.score import pack
from contextlib import contextmanager

TRIAL = 'reset-round2-032'
SHA = '65c95ff9662b4812202a317060aaa78106cc1eb0bcca622fe2d1cf99add531ff'
PANEL = Path(__file__).resolve().parents[2]/'experiments/phase-v/posted-witness.jsonl'
PIN = 'c00b81e939912e8edcdbbff53ac72448ff5ee2160abdc3700cdc5036e40a1d50'
SLOT = 'c623d12d13e18f0382e57e853528b6656858720305ac404868ae8b0a2eb5b5cf'


def evidence(slot,source,prefix=None,replay=False):
    import hashlib
    import json
    p = design.Service(design.BUS,'posted',True)
    require(fingerprint(source)==SHA and digest(PANEL)==PIN and slot['trial']==TRIAL
            and slot['task']==p.name and slot['verifier']==v.api.digest(Grade.identity())
            and hashlib.sha256(json.dumps(slot,sort_keys=True).encode()).hexdigest()==SLOT,
            'Different posted checker')
    seq = [(1,0,0,0,0,0,0,0),(0,1,0,0,0,0,0,0),(1,1,1,1,0,0,0,0)]
    require(list(score.predict(p,seq))==[(0,)*5]*3,'Reference differs')
    shape = SimpleNamespace(inputs=p.inputs+p.outputs,outputs=[(1,'bad')],observer=False)
    probe = pack(shape,[s+(0,)*5 for s in seq],[(0,)]*3,1)
    terminal = score.material(p,'terminal')
    fixed = source.replace('assign ready = active','assign ready = !rst && active')
    cases = [('parent-reset',source,probe,2),('parent-terminal',source,terminal,147),
             ('fixed-reset',fixed,probe,None),('fixed-terminal',fixed,terminal,None),
             ('alternate-reset',p.source('alternate'),probe,None)]
    for (k,text,m,index),r in zip(cases,read(PANEL),strict=True):
        result = (dict(status='pass',observations=m[2]) if index is None else
                  dict(status='counterexample',index=index,actual='1',expected='0',check='pins'))
        require(r['source']==fingerprint(text) and r['control']==k and r['task']==p.name
                and r['bench']==fingerprint(m[0]) and r['vectors']==fingerprint(m[1])
                and r['length']==m[2] and r['compile_exit']==r['run_exit']==0 and
                observation(r['opened'])==observation(r)==result,'Wrong timing evidence')
        if replay:
            require(observation(challenge.simulate(prefix,m,text))==result,'Changed witness')
    return dict(trial=TRIAL,source=SHA,expected_bad=0,actual_bad=1,panel=PIN)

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
