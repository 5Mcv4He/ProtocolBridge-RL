"""Predict the physical edge of each RTL fault by changing the stimulus/model."""
import json
import re
from . import scan_suite as a
from .scan_suite import require,c,check,fingerprint,scan_wire

ROOT = scan_wire.ROOT


def challenge(p,label,role):
    """An independent integer model operates on actual physical cycles."""
    rows = list(check.steps.trace(p,role))
    host = p.host_wins ^ (label in ('collision','paired'))
    capture = p.snapshot ^ (label=='mask_time')
    for i,(row,oracle) in enumerate(rows):
        rst,compact,phase,op,pin,choose,mask,we,addr,value = row
        if rst:
            bank = [0,0]
            dest = data = saved = incoming = 0
        else:
            old = bank.copy()
            if we:
                bank[addr] = value
        output = 0
        if not rst and (not compact or phase==(1 if label=='early' else 2)):
            if op==1:
                dest,data,saved = choose,old[choose],mask
            elif op==2:
                output = 2+(data%2)
                bit = incoming if compact and label!='sample' else pin
                data = data//2 + 32768*bit
            elif op==3:
                index = choose if label in ('owner','paired') else dest
                if not (host and we and index==addr):
                    enable = saved if capture else mask
                    value = (old[index]&~data) if p.clear else data
                    bank[index] = (old[index]&~enable)|(enable&value)
        if not rst and not phase:
            incoming = 1-pin
        for key,w,expected,observed in [('readback',2,2*oracle[0]+oracle[1],output),
                ('registers',32,65536*oracle[2]+oracle[3],65536*bank[0]+bank[1])]:
            if expected!=observed:
                return dict(status='counterexample',index=i,check=key,
                            expected=f'{expected:0{w}b}',actual=f'{observed:0{w}b}')
    return dict(status='pass',observations=len(rows))


def matrix():
    for p in a.inventory().values():
        for label in c.LEGAL+c.FAULTS:
            rtl = p.program(label)
            require(not check.policy(rtl),'Unsupported control')
            for role in ('terminal','public','heldout'):
                tb,vec,n = check.steps.material(p,role)
                obs = challenge(p,label,role)
                reward = int(label in c.LEGAL)
                a.cause(p,label,dict(observation=obs,reward=reward,evaluation_role=role))
                yield dict(task=p.name,label=label,role=role,reward=reward,initial=fingerprint(rtl),
                           source=fingerprint(check.ports.strip_comments(rtl)),
                           bench=fingerprint(tb),vectors=fingerprint(vec),result=obs)


def audit(report):
    require(report['verifier']==check.identity() and report['bank']==a.v.sha(ROOT/'scan.json'),
            'Unpinned source')
    controls = {}
    for r,item in zip(report['open'],matrix(),strict=True):
        require(item.items()<=r.items(),'Control drift')
        if r['role']=='terminal':
            controls[r['task'],r['label']] = r
    keys = [(p.name,k) for i,p in enumerate(a.inventory().values())
            for k in (c.LEGAL[i%2],c.FAULTS[i%6])]
    for z,key in zip(report['industrial'],keys,strict=True):
        item = controls[key]
        require(all(z[k]==item[k] for k in ('task','label','source','bench','vectors'))
                and z['compile_exit']==z['run_exit']==0 and item['result'].items()<=z.items()
                and all(re.fullmatch('[a-f0-9]{64}',z[k+'_sha256']) for k in ('compile','run')),
                'Changed industrial receipt')
    for r,s in zip(report['sessions'],a.allocation(),strict=True):
        require(r['condition']==s['condition'] and
                all(re.fullmatch('[a-f0-9]{64}',r[k]) for k in ('trace','outcome')),'Missing start')
    for key in ('open','industrial'):
        rows = report[key]
        require(all(0<r[k]<180 for r in rows for k in ('compile_seconds','run_seconds')),'Timer')
        yield dict(engine=key,runs=len(rows),compile=round(sum(r['compile_seconds'] for r in rows),3),
                   execute=round(sum(r['run_seconds'] for r in rows),3))


if __name__=='__main__':
    print(list(audit(json.loads((ROOT/'shadow.json').read_text()))))
