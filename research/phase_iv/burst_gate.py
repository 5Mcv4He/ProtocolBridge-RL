"""Independent packed-word audit of the two locations, snapshots and mutants."""
from functools import lru_cache
import json
import re

from . import burst_suite as a
from .burst_suite import require, fingerprint, c, check
from .audio_wire import ROOT


def shadow(p,label,role):
    redirect = label in ('redirect','dual')
    bypass = p.bypass^(label in ('race','dual'))
    loss = p.forget^(label=='stale')
    dominant = p.dominant^(label=='priority')
    # Keep one packed word and one four-bit mask per occupied slot.
    mem = [(0,0)]*8
    snap = []
    dst = left = alarm = 0
    for sample in check.steps.scenarios(role):
        rst,flush,clear,wc,wa,wv,wd,mask,rc,ra,rv,rd = sample
        lanes = diff = 0
        if rst or flush:
            if loss or rst:
                mem = [(0,0)]*8
            left = alarm = 0
            snap = []
        else:
            old = mem[:]
            if wc:
                dst,left = wa,4
            elif left:
                if wv:
                    index = (wa if redirect else dst)*4+4-left
                    word,valid = mem[index]
                    keep = sum(255<<(8*j) for j in range(4) if mask>>j&1)
                    mem[index] = (word&keep|wd&~keep,valid|15^mask)
                if wv or label=='skip':
                    left -= 1
            if rc:
                snap = (mem if bypass else old)[ra*4:ra*4+4]
            elif rv and snap:
                expect,lanes = snap.pop(0)
                delta = expect^rd
                for j in range(4):
                    if lanes>>j&1 and (delta>>(8*j))&255:
                        diff |= 1<<j
            if diff and not (clear and dominant):
                alarm = 1
            elif clear:
                alarm = 0
        yield (int(left>0),int(bool(snap)),lanes,diff,alarm)


def bits(z):
    a,b,c,d,e = z
    return f'{a}{b}{c:04b}{d:04b}{e}'


@lru_cache(maxsize=24)
def nominal(p,role):
    expected = tuple(want for row,want in check.steps.trace(p,role))
    require(expected==tuple(shadow(p,'parallel',role)),'Independent model drift')
    return expected


def differences(p,label,role):
    return [(i,bits(want),bits(got)) for i,(want,got) in enumerate(
        zip(nominal(p,role),shadow(p,label,role),strict=True)) if want!=got]


def challenge(p,label,role):
    delta = differences(p,label,role)
    if not delta:
        return dict(status='pass',observations=len(nominal(p,role)))
    i,want,got = delta[0]
    return dict(status='counterexample',index=i,check='result',expected=want,actual=got)


def distinguish(p,role):
    names = ('linear',)+c.FAULTS
    streams = {k:tuple(shadow(p,k,role)) for k in names}
    require(len(set(streams.values()))==len(names),'Unresolved behavioral collision')
    hidden = 0
    for ok,l,r,both in zip(*(streams[k] for k in ('linear','race','redirect','dual')),strict=True):
        if both==ok and (l!=ok or r!=ok):
            hidden += 1
    return hidden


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
    require(report['verifier']==check.identity() and report['bank']==a.v.sha(ROOT/'dram.json'),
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


def full(p,label,role):
    """Replace the stopping oracle with that fault's predicted WHOLE stream."""
    tb,vec,n = check.steps.material(p,role)
    predictions = shadow(p,label,role)
    data = ''.join(row[:-11]+bits(z)+'\n' for row,z in zip(vec.splitlines(),predictions,strict=True))
    return tb,data,n


def coverage(report):
    controls = iter(report['whole'])
    hidden = 0
    for p in a.inventory().values():
        for role in ('public','terminal','heldout'):
            hidden += distinguish(p,role)
            for k in c.FAULTS:
                tb,data,n = full(p,k,role)
                r = next(controls)
                require(r['task']==p.name and r['label']==k and r['role']==role and
                        r['source']==fingerprint(p.program(k)) and r['predictions']==fingerprint(data)
                        and r['bench']==fingerprint(tb) and r['observations']==n and r['status']=='pass'
                        and 0<r['seconds']<20,'Incomplete challenge')
    require(next(controls,None) is None,'Unexpected stream')
    return dict(masked_edges=hidden,elapsed=round(sum(r['seconds'] for r in report['whole']),3))


if __name__=='__main__':
    report = json.loads((ROOT/'burst.json').read_text())
    print(list(audit(report)),coverage(report))
