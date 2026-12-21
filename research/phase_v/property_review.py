"""Review, without changing, passes on a subset and failures on its exhaustive extension."""
from contextlib import contextmanager
from threading import RLock
from research.phase_iii import exchange
from research.phase_ii.audit import behavior,fingerprint,require
from .property_suite import engine
from . import collision

_LOCK = RLock()


def evidence(slot,source):
    obj, = (p for p in engine.contracts.objects() if p.name==slot['task'])
    require(slot['kind']==obj.family and slot['spec']==fingerprint(obj.spec()) and
            slot['verifier']==engine.v.api.digest(engine.Grade.identity()),'Wrong scoring contract')
    rule = engine.parse(obj,source.encode())
    public = engine.compare(obj,rule,'public')
    require(public==dict(pairs=24,hit=0,same=0,following=0),'No public pass')
    if slot['trial']==collision.TRIAL:
        require(fingerprint(source)==collision.SHA,'Changed audited candidate')
        collision.confirmation()
    for a in obj.vectors():
        for b in obj.vectors():
            want = engine.oracle(obj,a,b)
            got = engine.effect(obj,rule,a,b)
            if want!=got:
                return dict(trial=slot['trial'],source=fingerprint(source),current=a,following=b,
                            expected=want,observed=got,counts=engine.compare(obj,rule,'terminal'))
    raise ValueError('No counterexample')


@contextmanager
def review(pairs):
    """Serial replay only. Do not change any response, public signal or terminal reward."""
    with _LOCK:
        previous = exchange.behavior
        def checked(events,initial,submitted,reward):
            try:
                return behavior(events,initial,submitted,reward)
            except ValueError as exc:
                if str(exc)!='Investigate same-byte disagreement':
                    raise
                h = events[-1]['version']
                require(submitted and reward==0 and
                        {t['status'] for t in events if t.get('status') in ('PASS','FAIL')
                         and t['version']==h}=={'PASS'},'Unresolved public result')
                candidates = [(slot,src) for slot,src in pairs if slot['initial']==initial
                              and fingerprint(src)==h]
                require(candidates,'Submission not audited')
                for slot,src in candidates:
                    evidence(slot,src)
                return behavior(events,initial,submitted,None)
        try:
            exchange.behavior = checked
            yield
        finally:
            exchange.behavior = previous
