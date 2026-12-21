"""Isolate a false publication on a pause and a lost flag on a simultaneous read."""
from contextlib import contextmanager
from research.phase_ii.audit import fingerprint,require
from research.phase_iv6.coverage import read,digest
from . import frame_cases as prior
from .channels import v
from .submission_audit import observation,challenge
from .media import Grade,design
from task_families.clocked_services.score import pack

TRIAL = 'media-round2-135'
SHA = '0087e69de6599bee23f94b0069d5824b0ec8942a1537340765ac5c3a3be0674b'
PANEL = prior.ROOT/'audio-witness.jsonl'
PIN = 'd181794142d8e67bac3814f9f712922422feae2d98939722f18dc3e530d23eae'


def probes(p):
    reset = (1,0,0,0,0,0)
    bits = [(0,1,ws,1,0,0) for ws in (0,1) for i in range(8)]
    seq = [reset]+bits[:15]+[(0,0,1,0,0,0)]
    second = [reset]+bits+bits[:15]+[(0,1,1,0,1,0),(0,0,0,0,0,0)]
    expected = [(0,0,0,0)]*17
    other = expected[:16]+[(0,0,0,1)]+[(1,0,65535,0)]*15+[(1,0,65535,1),(1,0,65534,0)]
    require(list(Grade.steps.predict(p,seq))==expected and list(Grade.steps.predict(p,second))==other,
            'Different loss or pause semantics')
    return pack(p,seq,expected,1),pack(p,second,other,2)


def evidence(slot,source,prefix=None,replay=False):
    if slot['trial'] in prior.CASES:
        return prior.evidence(slot,source,prefix,replay)
    p, = [x for x in design.objects() if x.name=='stereo_mailbox_direct_replace_loss_design_v1']
    require(fingerprint(source)==SHA and digest(PANEL)==PIN and slot['trial']==TRIAL
            and slot['task']==p.name and slot['spec']==fingerprint(p.spec())
            and slot['verifier']==v.api.digest(Grade.identity()),'Different receiver')
    pause,take = probes(p)
    terminal = Grade.steps.material(p,'terminal')
    valid = source.replace('publish = !rst && right_done','publish = !rst && valid && right_done')
    fixed = valid.replace('publish && mailbox_full','publish && mailbox_full && !take')
    failed = {'parent-pause':(16,'0'*19,'0'*18+'1'),
              'parent-terminal':(86,'1110101010101010100','1110101010101010101'),
              'valid-take':(33,'1011111111111111100','1111111111111111100')}
    cases = [(k+'-'+mode,text,m) for k,text in [('parent',source),('valid',valid),('fixed',fixed)]
             for mode,m in [('pause',pause),('take',take),('terminal',terminal)]
             if (k,mode)!=('parent','take')]
    for (k,text,m),r in zip(cases,read(PANEL),strict=True):
        result = dict(status='pass',observations=m[2])
        if k in failed:
            i,want,got = failed[k]
            result = dict(status='counterexample',index=i,expected=want,actual=got,check='pins')
        require(r['source']==fingerprint(text) and r['control']==k and r['task']==p.name
                and r['bench']==fingerprint(m[0]) and r['vectors']==fingerprint(m[1])
                and r['length']==m[2] and r['compile_exit']==r['run_exit']==0 and
                observation(r['opened'])==observation(r)==result,'Wrong timing evidence')
        if replay:
            require(observation(challenge.simulate(prefix,m,text))==result,'Changed witness')
    return dict(trial=TRIAL,source=SHA,panel=PIN,partial_would_pass=True)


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
                        return prior.audit.behavior(events,initial,submitted,None)
            return original(events,initial,submitted,reward)
        try:
            prior.exchange.behavior = checked
            yield
        finally:
            prior.exchange.behavior = original
