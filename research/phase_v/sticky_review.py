"""Reproduce a checker reporting the current edge as previously stored."""
from contextlib import contextmanager
from types import SimpleNamespace
from research.phase_ii.audit import fingerprint,require
from research.phase_iv6.coverage import read,digest
from . import ack_review as prior
from .channels import v
from .submission_audit import observation,challenge
from .supervisors import Grade,design
from task_families.clocked_services.score import pack

TRIAL = 'supervisors-round2-068'
SHA = '89baba89a7f2bfa4941475890fea5cac60cdd5d8148d0e67a1972344efb1f440'
PANEL = prior.PANEL.with_name('sticky-witness.jsonl')
PIN = 'c282da0873a8ba3d939885628f37c8988e29f1add6c3a293dea5ea2b6ae5a558'


def evidence(slot,source,prefix=None,replay=False):
    if slot['trial']==prior.TRIAL:
        return prior.evidence(slot,source,prefix,replay)
    p = design.Supervisor(design.CAPTURE,'rise_clear',True)
    require(fingerprint(source)==SHA and digest(PANEL)==PIN and slot['trial']==TRIAL
            and slot['task']==p.name and slot['spec']==fingerprint(p.spec())
            and slot['verifier']==v.api.digest(Grade.identity()),'Different checker')
    seq = [(1,0,0,0,0,0)]+[(0,1,1,1,0,0)]*3+[(0,1,0,0,0,0)]
    # At the third high sample only the event is high. Storage changes at the edge.
    expected = [(0,0,0,0)]*3+[(0,1,0,0),(1,0,1,1)]
    require(list(Grade.steps.predict(p,seq))==expected,'Changed event model')
    io = SimpleNamespace(inputs=p.inputs+p.outputs,outputs=[(1,'bad')],observer=False)
    probe = pack(io,[s+o for s,o in zip(seq,expected)],[(0,)]*5,1)
    terminal = Grade.steps.material(p,'terminal')
    fixed = source[:source.index('always @(*) begin\n  pending')]+'''logic stored;
always @(posedge clk)
  stored <= !clear_state && !ack && (stored || event_now);
assign pending = !clear_state && stored;
'''+source[source.index('assign irq'):]
    cases = [('parent-rise',source,probe,3),('parent-terminal',source,terminal,596),
             ('fixed-rise',fixed,probe,None),('fixed-terminal',fixed,terminal,None),
             ('unary-rise',p.source('unary'),probe,None)]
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
    with prior.review(pairs):
        original = prior.exchange.behavior
        def checked(events,initial,submitted,reward):
            if events and events[-1].get('version')==SHA and submitted and reward==0:
                for s,t in pairs:
                    if s['initial']==initial and s['trial']==TRIAL and fingerprint(t)==SHA:
                        require({e['status'] for e in events if e.get('status') in ('PASS','FAIL')
                                 and e['version']==SHA}=={'PASS'},'Changed public history')
                        evidence(s,t)
                        return prior.behavior(events,initial,submitted,None)
            return original(events,initial,submitted,reward)
        try:
            prior.exchange.behavior = checked
            yield
        finally:
            prior.exchange.behavior = original
