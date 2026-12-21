"""Only admit a public pass / terminal failure with a bound two-tool counterexample."""
from contextlib import contextmanager
from functools import lru_cache
from research.phase_ii.audit import fingerprint,require
from research.phase_iii import exchange
from research.phase_iv6.coverage import read,digest
from verification_components.rtl_interface_v1 import ports
from . import audio_review,raster
from .channels import v
from .media import Grade
from .submission_audit import observation,challenge

PINS = {
    'media-round3-139':'dcaf57cd8ff1d4c52bf083e955b2026684893fe7437960eaf5042faba4f99c2c',
    'media-round3-108':'2a8265877c2d622536ed150bf62568c2b5aeb700a321ff6a9e3b1c938d42b85b',
    'media-round2-154':'2ae136352b50baf3ce54c061e3c54636f7f0deb36660a504ade1ec17ec46536b',
}


@lru_cache(maxsize=1)
def schedules():
    return {p.name:(p,m) for p,m in raster.jobs()}


def evidence(slot,source,prefix=None,replay=False):
    trial = slot['trial']
    if trial not in PINS:
        return audio_review.evidence(slot,source,prefix,replay)
    panel = raster.suite.ROOT/f'probe-{trial}-vcs.jsonl'
    p,m = schedules()[slot['task']]
    require(digest(panel)==PINS[trial] and slot['verifier']==v.api.digest(Grade.identity())
            and slot['spec']==fingerprint(p.spec()),'Changed capture contract')
    rtl = ports.strip_comments(source)
    materials = [('priority',m),('terminal',Grade.steps.material(p,'terminal'))]
    for (label,mat),r in zip(materials,read(panel),strict=True):
        require(r['control']==label and r['trial']==trial and r['delivery']==fingerprint(source)
                and r['task']==p.name and r['source']==fingerprint(rtl)
                and r['bench']==fingerprint(mat[0]) and r['vectors']==fingerprint(mat[1])
                and r['length']==mat[2] and r['compile_exit']==r['run_exit']==0
                and observation(r)==observation(r['opened']) and r['status']=='counterexample'
                and 0<=r['index']<mat[2] and r['actual']!=r['expected']
                and set(r['actual']+r['expected'])<={'0','1'},'Missing capture evidence')
        if replay:
            require(observation(challenge.simulate(prefix,mat,rtl))==observation(r),'Changed witness')
    return dict(trial=trial,source=fingerprint(source),panel=PINS[trial])


@contextmanager
def review(pairs):
    with audio_review.review(pairs):
        original = exchange.behavior
        def checked(events,initial,submitted,reward):
            if events and submitted and reward==0:
                for s,t in pairs:
                    if s['trial'] not in PINS or s['initial']!=initial:
                        continue
                    sha = fingerprint(t)
                    if events[-1].get('version')==sha:
                        require({e['status'] for e in events if e.get('status') in ('PASS','FAIL')
                                 and e['version']==sha}=={'PASS'},'Changed public history')
                        evidence(s,t)
                        return original(events,initial,submitted,None)
            return original(events,initial,submitted,reward)
        try:
            exchange.behavior = checked
            yield
        finally:
            exchange.behavior = original
