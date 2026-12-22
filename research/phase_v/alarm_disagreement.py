"""Only accept a public-pass discrepancy with an independent pin-level witness."""
from contextlib import contextmanager
from types import SimpleNamespace

from research.phase_iii import exchange
from research.phase_iv6.coverage import require,read,digest
from . import alarm_entry as entry

sim = entry.tasks.sim


def cancel():
    # One valid SOF, followed by reset before the line completes.
    # All monitor inputs are correct. The device is already quiescent on reset.
    shape = SimpleNamespace(inputs=[(1,'rst'),(1,'valid'),(1,'sof'),(1,'eol'),(8,'pixel'),
                                    (1,'active'),(1,'bad_line'),(1,'complete'),(8,'value')],
                            outputs=[(1,'bad')],observer=False)
    seq = [(1,0,0,0,0),(0,1,1,0,7),(1,0,0,0,0)]
    return sim.edge_audit.separate(sim.pack(shape,[r+(0,0,0,0) for r in seq],[(0,)]*3,1))


def challenge(slot,text,prefix):
    _,_,p = entry.consume.single(x for x in entry.ALARM.catalog()
                                if x[1]=={k:v for k,v in slot.items() if k!='trial'})
    require(not entry.Grade(p,prefix).policy(text),'Illegal submission')
    cases = {k:p.material(k) for k in ('public','terminal','heldout')}
    if p.device.family=='display_monitor':
        cases['cancel'] = cancel()
    for k,m in cases.items():
        for variant,raw in [('model',text),('alternate',p.reference(p.bank.engine.design.LEGAL[1],p.level))]:
            rtl = sim.ports.strip_comments(raw)
            fresh = sim.challenge.simulate(prefix,m,rtl)
            require(fresh['status'] in ('pass','counterexample'),'Unresolved witness')
            yield dict(task=slot['task'],control=slot['trial']+'-'+variant+'-'+k,variant=variant,stage=k,
                       delivery=sim.fingerprint(raw),length=m[2],bench=sim.fingerprint(m[0]),
                       vectors=sim.fingerprint(m[1]),source=sim.fingerprint(rtl),expect=sim.observation(fresh)),m,rtl


PINS = {'alarm-round1-001':'b40ddfde0a36bc25a8f4a1aca05930fb61b5f6f34721a00115dd7fb58a0d442e'}


def evidence(slot,text,prefix=None,replay=False):
    trial = slot['trial']
    path = entry.DATA/('disagreement-'+trial+'.jsonl')
    require(digest(path)==PINS[trial],'Changed exception evidence')
    receipts = list(read(path))
    official = {}
    for r in receipts:
        require(r['task']==slot['task'] and r['compile_exit']==r['run_exit']==0 and
                sim.observation(r)==r['expect'],'Unexpected external grade')
        if r['variant']=='model':
            require(r['delivery']==sim.fingerprint(text),'Wrong file')
            official[r['stage']] = r['status']
        else:
            require(r['variant']=='alternate' and r['status']=='pass','Bad control')
    require(official['public']=='pass' and official['terminal']=='counterexample','Unresolved difference')
    if replay:
        for (i,_,_),r in zip(challenge(slot,text,prefix),receipts,strict=True):
            require(i.items()<=r.items(),'Disagreement not reproduced')
    return dict(trial=trial,source=sim.fingerprint(text),panel=PINS[trial])


@contextmanager
def review(pairs):
    """Suppress only the equality assumption in process metrics. Preserve terminal failure."""
    original = exchange.behavior
    def checked(events,initial,submitted,reward):
        if events and submitted and reward==0:
            for slot,text in pairs:
                if slot['trial'] not in PINS or slot['initial']!=initial:
                    continue
                sha = sim.fingerprint(text)
                if events[-1].get('version')==sha:
                    require({e['status'] for e in events if e.get('status') in ('PASS','FAIL')
                             and e['version']==sha}=={'PASS'},'Changed public history')
                    evidence(slot,text)
                    return original(events,initial,submitted,None)
        return original(events,initial,submitted,reward)
    try:
        exchange.behavior = checked
        yield
    finally:
        exchange.behavior = original
