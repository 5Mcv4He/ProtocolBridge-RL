"""Check control predictions with an independent parallel syndrome table."""
import json
import re
from functools import lru_cache

from . import page_suite as a
from .page_suite import require,c,check,fingerprint,flash_wire

ROOT = flash_wire.ROOT


def remainder(x):
    y = x<<16
    while y>=65536:
        y ^= 0x18005<<(y.bit_length()-17)
    return y


TABLE = tuple(map(remainder,range(256)))


@lru_cache(maxsize=24)
def rows(p,role):
    return list(check.steps.trace(p,role))


def challenge(p,label,role):
    """Rebuild fields at their byte times. Never buffer or slice a whole page."""
    index = None
    arm = p.latest ^ (label in ('commit','dual'))
    for i,(row,goal) in enumerate(rows(p,role)):
        rst,abort,valid,first,ack,byte = row
        error = done = 0
        if rst or ack:
            value = pending = 0
        if rst or abort:
            index = None
        if not rst and valid and first and (not abort or p.restart):
            index = field = signature = 0
            state = 0x4e4f if label=='seed' else 0x4f4e
        use = bool(not rst and valid and index is not None)
        require(bool(goal[0])==(use and index<254),'Wrong CRC valid window')
        if use:
            if index<254:
                if goal[1]!=state:
                    return dict(status='counterexample',index=i,check='seed',
                                expected=f'{goal[1]:016b}',actual=f'{state:016b}')
                state = ((state*256)&65535)^TABLE[(state>>8)^byte]
            if index<4:
                signature = signature*256+byte
            if 80<=index<84:
                if label=='isolation':
                    value = (field<<(8*(84-index)))&0xffffffff
                field += byte<<(8*(index-80))
            if index==254:
                tail = byte
            if index==255:
                done = 1
                stamp = byte*256+tail if label not in ('dual','tail') else tail*256+byte
                error = int(state!=stamp)+2*int(label!='header' and signature!=0x4f4e4649)
                if error and p.invalidate:
                    pending = value = 0
                if not error and (not pending or arm):
                    pending,value = 1,field
                index = None
            else:
                index += 1
        expected = goal[2:]
        actual = (int(index is not None),done,error,pending,value)
        if expected!=actual:
            def bits(values):
                return ''.join(f'{q:0{w}b}' for q,w in zip(values,[1,1,2,1,32],strict=True))
            return dict(status='counterexample',index=i,check='result',
                        expected=bits(expected),actual=bits(actual))
    return dict(status='pass',observations=i+1)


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
    require(report['verifier']==check.identity() and report['bank']==a.v.sha(ROOT/'flash.json'),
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
    print(list(audit(json.loads((ROOT/'page.json').read_text()))))
