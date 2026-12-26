"""Repeat an input row across clock edges; observers can see stale peripheral data."""
from collections import Counter
from importlib import import_module
from types import SimpleNamespace
import json
from . import replication,systems,contracts,probes
from .holdout import REPORT
from ..archive import save
from research.phase_vi.assets import pin,require


def tasks():
    for mod in systems.SUITES+replication.GROUPS:
        design=import_module('task_families.'+mod+'.design')
        for c in design.objects():
            yield mod,c,design.LEGAL


def repeated(mod,c):
    g=contracts.verifier(mod,c)
    iw=sum(w for w,_ in c.inputs)
    ow=sum(w for w,_ in c.outputs)
    lines=g.steps.material(c,'public')[1].splitlines()
    def values(line):
        tail=line[:iw]
        for w,n in c.inputs:
            yield int(tail[:w],2)
            tail=tail[w:]
    seq=[tuple(values(line)) for line in lines[:900]]
    require(seq[0][0]==1,'Reset required')
    stream=[]
    # Keep part of the original prefixes intact. In each replay, repeat
    # only one phase modulo 5, shifting the phase through the five runs.
    for phase in range(5):
        for i,row in enumerate(seq):
            stream.extend([row]*(3 if i%5==phase else 1))
    samples=list(g.steps.predict(c,stream))
    def binary(ports,xs):
        return ''.join(format(x,'0'+str(w)+'b') for x,(w,_) in zip(xs,ports,strict=True))
    pins=[]
    for lag in ([0,1,2] if c.observer else [0]):
        prev=None
        if lag==2:
            second=[]
            for i,inp in enumerate(stream):
                if not i or inp!=stream[i-1]:
                    j=i+int(i+1<len(stream) and stream[i+1]==inp)
                second.append(binary(c.outputs,samples[j]))
        for i,(inp,out) in enumerate(zip(stream,samples,strict=True)):
            bits=binary(c.inputs,inp)
            expected=binary(c.outputs,out)
            if c.observer:
                if prev is None or inp!=previous:
                    prev=expected
                got=prev if lag else expected
                if lag==2:
                    # On a repeated run, hold the value expected on the second sample
                    # throughout, so both mismatch polarities can be exercised.
                    got=second[i]
                bits+=got
                expected=str(int(got!=expected))
                previous=inp
            pins.append(bits+expected)
    if c.observer:
        ports=SimpleNamespace(inputs=c.inputs+[(w,'got_'+n) for w,n in c.outputs],outputs=[(1,'bad')])
        width=1
    else:
        ports=c
        width=ow
    changes=sum(a[:-width]==b[:-width] and a[-width:]!=b[-width:] for a,b in zip(pins,pins[1:]))
    return ports,pins,width,changes


def inspect(src,case):
    ports,pins,width,_=case
    observed,_=probes.observe(ports,src,pins)
    errors=[i for i,(actual,row) in enumerate(zip(observed,pins,strict=True)) if actual!=row[-width:]]
    return dict(errors=len(errors),first=errors[0] if errors else None,behavior=pin(str(observed)))


def qualify():
    for mod,c,legal in tasks():
        panel=repeated(mod,c)
        require(panel[-1]>0,'Vacuous: '+c.name)
        for option in legal:
            require(not inspect(c.source(option),panel)['errors'],'Control: '+c.name+'/'+option)
        yield dict(task=c.name,family=mod,observer=c.observer,inputs=pin(str(panel[1])),
                   edges=len(panel[1]),changes=panel[-1],legal=len(legal))


def history():
    from research.phase_v import registry
    selected={c.name for _,c,_ in tasks()}
    root=REPORT.parents[1]/'phase-v'
    known={x['trial']:x for x in registry.query(latest=True)}
    for p in sorted(root.glob('**/records.jsonl')):
        for j,row in enumerate(p.open(),1):
            if '"submission"' not in row:
                continue
            d=json.loads(row)
            meta=d.get('slot')
            if not isinstance(meta,dict) or meta.get('task') not in selected or meta.get('trial') not in known:
                continue
            prev=known[meta['trial']]
            if prev['reward']!=1:
                continue
            src=d['submission']
            require(d['terminal']['source_sha256']==pin(src),'Wrong file')
            yield dict(trial=meta['trial'],source=pin(src),current=prev['current_reward'],
                       task=meta['task'],path=str(p.relative_to(root)),line=j),src


def check():
    from collections import defaultdict
    index=defaultdict(list)
    seen=set()
    for meta,src in history():
        require(meta['trial'] not in seen,'Duplicate')
        index[meta['task']].append((meta,src))
        seen.add(meta['trial'])
    for mod,c,legal in tasks():
        if c.name not in index:
            continue
        panel=repeated(mod,c)
        for meta,src in index[c.name]:
            yield dict(meta,**inspect(src,panel))


if __name__=='__main__':
    import sys
    if len(sys.argv)>1:
        controls=list(qualify())
        print(len(controls),sum(bool(x['changes']) for x in controls))
        save(REPORT/'edge-panel.ndjson.gz',controls)
    else:
        rows=list(check())
        print(len(rows),Counter((v['current'],bool(v['errors'])) for v in rows))
        save(REPORT/'edge-history.ndjson.gz',rows)
