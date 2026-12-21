"""Check the timing of an interrupt when software acknowledges an existing event."""
from pathlib import Path
from .channels import v
from .supervisors import Grade,design
from .submission_audit import observation,challenge
from .property_review import _LOCK
from research.phase_ii.audit import behavior,fingerprint,require
from research.phase_iii import exchange
from research.phase_iv6.coverage import read,digest
from task_families.clocked_services.score import pack
from contextlib import contextmanager

TRIAL = 'supervisors-round1-039'
SHA = '8ebfe67ed08cdb2659bd228e97335f1af9918b361032ae1b303223532b5c15bd'
PANEL = Path(__file__).resolve().parents[2]/'experiments/phase-v/ack-witness.jsonl'
PIN = '94aad394330d590fa1e8f0c51812ac750ec05382113be6e2f5dd2ac7f7287d94'


def evidence(slot,source,prefix=None,replay=False):
    p = design.Supervisor(design.CAPTURE,'both_clear',False)
    require(fingerprint(source)==SHA and digest(PANEL)==PIN and slot['trial']==TRIAL
            and slot['task']==p.name and slot['spec']==fingerprint(p.spec())
            and slot['verifier']==v.api.digest(Grade.identity()),'Different supervisor')
    seq = [(1,0,0,0,0,0)]+[(0,1,1,1,0,0)]*3+[(0,1,0,0,1,0)]
    expected = [(0,0,0,0)]*3+[(0,1,0,0),(1,0,1,1)]
    require(list(Grade.steps.predict(p,seq))==expected,'Reference differs')
    ack = pack(p,seq,expected,191)
    terminal = Grade.steps.material(p,'terminal')
    fixed = source.replace(' && !ack;',';')
    cases = [('parent-ack',source,ack,4),('parent-terminal',source,terminal,885),
             ('fixed-ack',fixed,ack,None),('fixed-terminal',fixed,terminal,None),
             ('unary-ack',p.source('unary'),ack,None)]
    for (k,text,m,index),r in zip(cases,read(PANEL),strict=True):
        result = (dict(status='pass',observations=m[2]) if index is None else
                  dict(status='counterexample',index=index,actual='1010',expected='1011',check='pins'))
        require(r['source']==fingerprint(text) and r['control']==k and r['task']==p.name
                and r['bench']==fingerprint(m[0]) and r['vectors']==fingerprint(m[1])
                and r['length']==m[2] and r['compile_exit']==r['run_exit']==0 and
                observation(r['opened'])==observation(r)==result,'Wrong timing evidence')
        if replay:
            require(observation(challenge.simulate(prefix,m,text))==result,'Changed witness')
    return dict(trial=TRIAL,source=SHA,expected_irq=1,actual_irq=0,panel=PIN)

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
