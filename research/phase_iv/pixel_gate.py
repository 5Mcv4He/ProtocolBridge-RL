"""Independently predict the line alarms and first differing bit of each control."""
import json
import re
from . import pixel_suite as a
from .pixel_suite import require,c,check,fingerprint,pixel_wire

ROOT = pixel_wire.ROOT


def challenge(p,label,role):
    """Fixed delay registers and a bitmask replace the oracle's indexed log."""
    for i,(row,oracle) in enumerate(check.steps.trace(p,role)):
        rst,ce,wide,v,h,en,pixel,known,dv,dh,de,dst = row
        flags = fresh = 0
        if rst:
            last = None
            delay = [None]*p.depth
            seen = 0
        else:
            if ce and delay[0] is not None:
                sv,sh,se,src,start,full = delay[0]
                if start:
                    seen = 0
                if label in ('lane','dual'):
                    full = p.adaptive and wide
                active = se or de if label=='idle' else se and de
                if active and (src^dst)&(0xffffff if full else 0xffff):
                    flags |= 1
                if se!=de:
                    flags |= 2
                if (sv,sh)!=(dv,dh) or (label!='sync' and not known):
                    flags |= 4
                if flags:
                    fresh = int(bool(flags&~seen) if p.per_kind^(label=='history') else seen==0)
                seen |= flags
            if ce or label in ('stalls','dual'):
                start = last is None or last>h
                if start:
                    mode = not p.adaptive or wide
                last = h
                delay = delay[1:]+[(v,h,en,pixel,start,mode)]
        if oracle!=(flags,fresh):
            return dict(status='counterexample',index=i,check='alarm',
                        expected=f'{oracle[0]:03b}{oracle[1]}',actual=f'{flags:03b}{fresh}')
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
    require(report['verifier']==check.identity() and report['bank']==a.v.sha(ROOT/'display.json'),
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
    print(list(audit(json.loads((ROOT/'view.json').read_text()))))
