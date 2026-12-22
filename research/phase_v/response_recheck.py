"""Isolate a short public witness or positive control in a fresh simulator per submission."""
from pathlib import Path

from research.phase_ii.audit import fingerprint, require
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import read
from verification_components.rtl_interface_v1 import ports
from . import consume, replay, suite, workbench
from .response_history import design, base, grouped, search

DATA = suite.ROOT/'response-probes'
PIN = '433513e81dd6f684aeed2fec758f65e0f09020b18f92d569c1fa93af727974ef'


def jobs():
    rows = {r['trial']:r for r in consume.authenticated(DATA/'transfer.jsonl',PIN) if r['submitted']}
    for doc in replay.documents():
        trial = doc['slot']['trial']
        if trial not in rows:
            continue
        item = rows.pop(trial)
        device, = (d for d in design.design.objects() if d.name == item['task'])
        code = doc['submission']
        grade = workbench.BANKS['slots'].engine.Grade(device)
        require(not device.observer and not grade.policy(code)
                and fingerprint(code)==item['source']==doc['audit']['source']
                and suite.v.api.digest(grade.files)==doc['slot']['verifier']
                and item['reward']==doc['terminal']['reward'], 'Unrecognized submission')
        if item['shortest']:
            # Skip only the automatic reset comparison. Still clock the reset.
            words = [tuple(item['shortest'])]
            stage = 'active'
        elif item['reset_differences']:
            words = [min(grouped(device.family)[0],key=lambda w:(len(w),w))]
            stage = 'reset'
        else:
            words = [search.solutions(p)[0] for p in design.objects() if p.base==device.family]
            stage = 'positive'
        seq, want = [], []
        for word in words:
            ticks, predictions = design.observe(device.family,word)
            seq.extend(ticks)
            want.extend(predictions[design.devices(device.family).index(device)])
        tb, vectors, n = base.edge_audit.separate(base.packer.pack(device,seq,want,1))
        if stage=='active':
            require(tb.count('if(answer!==actual)')==1, 'Unknown monitor')
            tb = tb.replace('if(answer!==actual)','if(i!=0 && answer!==actual)')
        src = ports.strip_comments(code)
        info = dict(task=device.name,control=trial,stage=stage,delivery=item['source'],
                    source=fingerprint(src),length=n,vectors=fingerprint(vectors),bench=fingerprint(tb),
                    sample=item['sample'] if stage=='active' else 0 if stage=='reset' else None)
        yield info, (tb,vectors,n), src
    require(not rows, 'Lost submission')


def verify(info, result):
    if info['stage']=='positive':
        require(observation(result)==dict(status='pass',observations=info['length']), 'Positive control failed')
    else:
        require(result['status']=='counterexample' and result['check']=='pins'
                and result['actual']!=result['expected'] and result['index']==info['sample'],
                'Witness mismatch')


def opened(prefix):
    for info, mat, src in jobs():
        result = base.challenge.simulate(prefix,mat,src)
        verify(info, result)
        yield dict(info,**result)


def audit(prefix=None):
    for (info,mat,src),a,b in zip(jobs(),read(DATA/'samples-open.jsonl'),read(DATA/'samples-vcs.jsonl'),strict=True):
        for r in (a,b):
            require(info.items()<=r.items(),'Unbound recheck')
            verify(info,r)
        require(observation(a)==observation(b),'Cross-tool mismatch')
        require(all(b[k+'_exit']==0 and b[k+'_seconds']>0 and len(b[k+'_sha256'])==64
                    for k in ('compile','run')), 'Industrial receipt incomplete')
        if prefix is not None:
            require(observation(base.challenge.simulate(prefix,mat,src))==observation(a),'Replay changed')
