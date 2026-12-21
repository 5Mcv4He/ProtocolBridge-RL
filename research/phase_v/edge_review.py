"""Qualifying a transition and owning the stored result are separate obligations."""
from contextlib import contextmanager
from research.phase_ii.audit import require,fingerprint,behavior
from research.phase_iii import exchange
from research.phase_iv6.coverage import read,digest
from task_families.clocked_services.score import pack
from . import sticky_review as earlier
from .channels import v
from .supervisors import Grade,design
from .submission_audit import observation,challenge

PINS = {
    'supervisors-round3-013':('falling','rise_clear',3148,'0011',
        'ee21ec6033bd28c34227fa604020232943b4d4e6887d2c97411b6822062363ee',
        '6f6b52e4dd65e0a4ce8eb540874416ef8bf770a58bafd619203ee72ae7d447a4'),
    'supervisors-round3-015':('procedural','both_clear',3703,'0001',
        '087ea9c7b0c3bd86b31e7282cf8ff313b104ac83f1da1df0d4ff454b4541fff8',
        '497aa6d10374d250701c1d5f1f75532ce2a8bd205831606674ea399f82adc233')
}


def controls(src,mode):
    low = (0,1,1,0,0,0)
    if mode=='rise_clear':
        # Ack the rising edge. A later falling edge cannot set a rising-only interrupt.
        rows = [(1,0,0,0,0,0)]+[(0,1,1,1,1,0)]*3+[low]*4
        fixed = src.replace('else if (change)','else if (change && pin)')
    else:
        # Ack after two events. Both stored pending and unmasked irq must clear.
        rows = [(1,1,1,1,1,1)]+[(0,1,1,1,0,0)]*3+[low]*3+[(0,1,1,0,1,0),low]
        tail = src[src.index('  always_ff'):].replace('pending','stored').replace('state_bit <=','prior_level <=')
        fixed = src[:src.index('  always_comb')]+"""  logic stored, prior_level;
  assign state_bit = enable && !rst && prior_level;
  assign pending = enable && !rst && stored;
  assign irq = pending && !mask;
  assign event_now = enable && !rst && tick && (pin != state_bit) && (count == 2'd2);

"""+tail
    return rows,fixed


def evidence(slot,source,prefix=None,replay=False):
    trial = slot['trial']
    if trial not in PINS:
        return earlier.evidence(slot,source,prefix,replay)
    tag,mode,index,actual,sha,pin = PINS[trial]
    path = earlier.PANEL.with_name(tag+'-witness.jsonl')
    p = design.Supervisor(design.CAPTURE,mode,False)
    require(digest(path)==pin and fingerprint(source)==sha and slot['task']==p.name and
            slot['spec']==fingerprint(p.spec()) and slot['verifier']==v.api.digest(Grade.identity()),
            'Unmatched supervision delivery')
    rows,fixed = controls(source,mode)
    expected = list(Grade.steps.predict(p,rows))
    require(expected[-1]==(0,0,0,0),'Pending after clear')
    short = pack(p,rows,expected,1)
    terminal = Grade.steps.material(p,'terminal')
    receipts = iter(read(path))
    for k,z in [('parent',source),('fixed',fixed),('unary',p.source('unary'))]:
        for role,m in [('probe',short),('terminal',terminal)]:
            want = dict(status='pass',observations=m[2])
            if k=='parent':
                want = dict(status='counterexample',check='pins',index=index if role=='terminal'
                            else len(rows)-1,expected='0000',actual=actual)
            if replay:
                require(observation(challenge.simulate(prefix,m,z))==want,'Changed open replay')
            if tag=='procedural' and k=='parent' and role=='probe':
                continue  # no industrial simulation after a compile rejection
            r = next(receipts)
            require(r['control']==k+'-'+role and r['source']==fingerprint(z)
                    and r['task']==p.name and r['bench']==fingerprint(m[0])
                    and r['vectors']==fingerprint(m[1]) and r['length']==m[2]
                    and observation(r['opened'])==want,'Unexpected edge witness')
            if tag=='procedural' and k=='parent':
                require(r['status']=='compile_error' and r['compile_exit']!=0 and
                        r['reason']=='incompatible procedural drivers' and 'run_exit' not in r,
                        'Missing compile rejection')
            else:
                require(r['compile_exit']==r['run_exit']==0 and observation(r)==want,'VCS drift')
    require(next(receipts,None) is None,'Extra review')
    return dict(trial=trial,source=sha,panel=pin,mode=tag)


@contextmanager
def review(pairs):
    with earlier.review(pairs):
        original = exchange.behavior
        def checked(events,initial,submitted,reward):
            if events and submitted and reward==0:
                for s,t in pairs:
                    if s['initial']!=initial or s['trial'] not in PINS:
                        continue
                    h = PINS[s['trial']][-2]
                    if events[-1].get('version')==h and fingerprint(t)==h:
                        require({e['status'] for e in events if e.get('status') in ('PASS','FAIL')
                                 and e['version']==h}=={'PASS'},'Changed public history')
                        evidence(s,t)
                        return behavior(events,initial,submitted,None)
            return original(events,initial,submitted,reward)
        try:
            exchange.behavior = checked
            yield
        finally:
            exchange.behavior = original
