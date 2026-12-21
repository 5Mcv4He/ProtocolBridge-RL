"""LIN carry is folded above 255, not when equal to 255."""
from contextlib import contextmanager
from pathlib import Path
from research.phase_ii.audit import fingerprint,require,behavior
from research.phase_iii import exchange
from research.phase_iv6.coverage import read,digest
from task_families.clocked_services.score import pack
from .channels import v
from .frames import Grade,design
from .property_review import _LOCK
from .submission_audit import observation,challenge

TRIAL = 'frames-round3-008'
SHA = '0cfc27f8ecae4169299a45a08a07aa98a94322cafb777031a015023c1566e85b'
PANEL = Path(__file__).resolve().parents[2]/'experiments/phase-v/lin-witness.jsonl'
PIN = '4860fb0e42faec7ab8a3e81219ac2e8df192bb32f1e5788068867eb59f7357d0'


def cases(p,src):
    fixed = src.replace("sum > 10'd509","sum > 10'd510").replace("sum > 10'd254","sum > 10'd255")
    for k,z in [('parent',src),('fixed',fixed)]:
        for role,x,y in [('one',109,0),('two',255,109),('terminal',0,0)]:
            seq = [(1,0,0,0,0,0),(0,0,0,1,146,1)]+[(0,0,0,0,i,1) for i in (x,y,0)]
            expected = [(0,)*6]*2+[(1,0,0,0,0,0)]*2+[(1,1,0,0,0,0)]
            if role=='terminal':
                m = Grade.steps.material(p,role)
            else:
                require(list(Grade.steps.predict(p,seq))==expected,'Wrong LIN commit')
                m = pack(p,seq,expected,1)
            result = dict(status='pass',observations=m[2])
            if k=='parent':
                result = dict(status='counterexample',index=4083 if role=='terminal' else 4,
                              expected='110'+'0'*18,actual='101'+'0'*18,check='pins')
            yield k+'-'+role,z,m,result


def evidence(slot,source,prefix=None,replay=False):
    p, = [x for x in design.objects() if x.name=='lin_service_enhanced_drain_design_v1']
    require(fingerprint(source)==SHA and digest(PANEL)==PIN and slot['trial']==TRIAL
            and slot['task']==p.name and slot['spec']==fingerprint(p.spec())
            and slot['verifier']==v.api.digest(Grade.identity()),'Different endpoint')
    for (k,text,m,result),r in zip(cases(p,source),read(PANEL),strict=True):
        require(r['source']==fingerprint(text) and r['control']==k and r['task']==p.name
                and r['bench']==fingerprint(m[0]) and r['vectors']==fingerprint(m[1])
                and r['length']==m[2] and r['compile_exit']==r['run_exit']==0 and
                observation(r['opened'])==observation(r)==result,'Wrong carry evidence')
        if replay:
            require(observation(challenge.simulate(prefix,m,text))==result,'Changed witness')
    return dict(trial=TRIAL,source=SHA,panel=PIN,sums=[255,510])


@contextmanager
def review(pairs):
    with _LOCK:
        original = exchange.behavior
        def checked(events,initial,submitted,reward):
            if events and events[-1].get('version')==SHA and submitted and reward==0:
                for s,t in pairs:
                    if s['initial']==initial and s['trial']==TRIAL and fingerprint(t)==SHA:
                        require({e['status'] for e in events if e.get('status') in ('PASS','FAIL')
                                 and e['version']==SHA}=={'PASS'},'Changed public history')
                        evidence(s,t)
                        return behavior(events,initial,submitted,None)
            return original(events,initial,submitted,reward)
        try:
            exchange.behavior = checked
            yield
        finally:
            exchange.behavior = original
