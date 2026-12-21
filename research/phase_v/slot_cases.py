"""Repeated reset fault on a different scoreboard. Bind the new submission independently."""
from . import slot_review as prior
from research.phase_ii.audit import require,fingerprint
from research.phase_iv6.coverage import read,digest
from task_families.clocked_services.score import pack
from .channels import v
from .slots import Grade,design
from .submission_audit import observation,challenge

from contextlib import contextmanager

CASES = {
    'slots-round3-012':('return','8a84e0c19e58ff1a7a039022704b17d2b17fe2c27a658f366526dc6084f0a3c0',
                        'eb4c79ef1157d017f2a2bf5330102b6c673d56b444959b885fd532aee72a2f42'),
    'slots-round2-002':('orphan','6cb8794e539495f05f7a85a82f5b8f8e02d40a629c075e285bf9fe14ff661ef0',
                        '2232d0100932c5a6ccd48f22e7ce778831f9a755c897d404514b68bf324ab3f2'),
    'slots-round2-022':('beat','25ea2895dfb84290329dc910799ad40a0f74a0771ab0d54784244770b77cdea8',
                        '5cc164f29281daba2cab149cf5ce91c2d23ffe2f3a44408c2b0045c9b986d62e')
}


def evidence(slot,source,prefix=None,replay=False):
    trial = slot['trial']
    if trial==prior.TRIAL:
        return prior.evidence(slot,source,prefix,replay)
    require(trial in CASES,'Unreviewed disagreement')
    mode,sha,pin = CASES[trial]
    panel = prior.PANEL.with_name(mode+'-witness.jsonl')
    require(fingerprint(source)==sha and digest(panel)==pin,'Different delivery')
    c, = (x for x in design.objects() if x.name==slot['task'])
    require(c.observer==(mode=='orphan') and slot['spec']==fingerprint(c.spec()) and
            slot['verifier']==v.api.digest(Grade.identity()),'Changed slot contract')
    if c.observer:
        signal = 'orphan'
        seq = [(1,0,0,0,0,1,0,0)]*32
        expected = [(0,0,0,0,0)]*32
        errors = {'terminal':(14,'1'),'witness':(0,'1')}
    else:
        # A matching return coincident with reset must expose no previous address or last.
        signal = 'valid_beat' if mode=='return' else 'valid'
        seq = [(1,0,0,0,0,0,0,0),(0,1,0,0,36,0,0,0),(1,0,0,0,0,1,0,0)]
        expected = [(0,0,0,0,0),(1,0,0,0,0),(0,0,0,0,0)]
        errors = {'terminal':(83,'0011001000100'),'witness':(2,'0010010010000')}
    corrected = source.replace(signal+' = beat',signal+' = !rst && beat')
    require(list(Grade.steps.predict(c,seq))==expected,'Wrong expected pins')
    witness = pack(c,seq,expected,704)
    public,terminal = (Grade.steps.material(c,role) for role in ('public','terminal'))
    cases = [('public',source,public),('terminal',source,terminal),('witness',source,witness),
             ('corrected',corrected,witness),('corrected_terminal',corrected,terminal)]
    for (k,text,m),row in zip(cases,read(panel),strict=True):
        result = dict(status='pass',observations=m[2])
        if k in errors:
            index,actual = errors[k]
            result = dict(status='counterexample',index=index,actual=actual,
                          expected='0'*len(actual),check='pins')
        require(row['task']==c.name and row['source']==fingerprint(text) and row['control']==k and
                row['delivery']==sha and row['bench']==fingerprint(m[0]) and
                row['vectors']==fingerprint(m[1]) and row['length']==m[2] and
                row['compile_exit']==row['run_exit']==0 and
                observation(row['opened'])==observation(row)==result,'Wrong reset evidence')
        if replay:
            require(observation(challenge.simulate(prefix,m,text))==result,'Fresh replay drift')
    return dict(trial=trial,source=sha,mode=mode,panel=pin)


@contextmanager
def review(pairs):
    with prior.review(pairs):
        original = prior.exchange.behavior
        def checked(events,initial,submitted,reward):
            if events and submitted and reward==0:
                for s,t in pairs:
                    if s['initial']!=initial or s['trial'] not in CASES:
                        continue
                    sha = CASES[s['trial']][1]
                    if events[-1].get('version')==sha and fingerprint(t)==sha:
                        require({e['status'] for e in events if e.get('status') in ('PASS','FAIL')
                                 and e['version']==sha}=={'PASS'},'Changed public history')
                        evidence(s,t)
                        return prior.behavior(events,initial,submitted,None)
            return original(events,initial,submitted,reward)
        try:
            prior.exchange.behavior = checked
            yield
        finally:
            prior.exchange.behavior = original
