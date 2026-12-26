"""Explicit short witnesses, checked repairs and versioned eligibility amendments."""
from collections import Counter
import gzip
import json
from pathlib import Path
from types import SimpleNamespace
import re
from research.phase_vi.assets import pin,require
from . import repeat_edges as edge,stutter,systems,contracts,probes
from .holdout import REPORT
from ..archive import save


def minimal(c):
    z=(0,)*len(c.outputs)
    if c.family=='bus_controller':
        return stutter.trace(c)
    if c.family=='queue':
        seq=[(1,0,0,0,0)]+[(0,0,1,0,63)]*4
        expected=[z,(1,0,0,0),(1,0,0,1),(1,0,0,2),(0,0,0,3)]
    elif c.family=='router_ownership':
        seq=[(1,0,0,0,0,0,0,0),(0,1,3,0,1,0,0,0),(0,2,0,5,1,0,0,0)]+[(0,0,0,0,0,1,19,3)]*2
        expected=[z,(1,0,0,0,0,0),(2,0,0,0,0,1),(0,1,3,19,1,2),(0,2,5,19,1,1)]
    elif c.family=='spmi':
        header=(0,0,0,1,42,0,0)
        pair=(0,0,1,0,1,1,0)
        seq=[(1,0,0,0,0,0,0),header,(0,0,0,0,0,1,1),(0,0,0,0,0,1,1),header,pair,pair]
        expected=[z,z,(1,0,0,0,0,0),(1,1,0,0,0,0),(0,0,0,0,1,0),(1,0,0,0,1,0),(1,1,0,0,0,0)]
    else:
        raise ValueError(c.name)
    mod=next(m for m,contract,_ in edge.tasks() if c.name==contract.name)
    require(list(contracts.verifier(mod,c).steps.predict(c,seq))==expected,'Manual expectation differs')
    ports=c
    if c.observer:
        ports=SimpleNamespace(inputs=c.inputs+[(w,'got_'+n) for w,n in c.outputs],outputs=[(1,'bad')])
    lines=[]
    for i,(u,v) in enumerate(zip(seq,expected,strict=True)):
        if c.observer:
            got=expected[-2] if c.family=='queue' and i==len(seq)-1 else v
            u,v=u+got,(int(got!=v),)
        lines.append(''.join(format(x,'0'+str(w)+'b') for x,(w,k) in
                            zip(u+v,ports.inputs+ports.outputs,strict=True)))
    return ports,lines


def patch(c,src):
    if c.family=='bus_controller':
        return stutter.repaired(src)
    if c.family=='queue':
        before,after=src.split('always_ff')
        before=before.replace('always_comb begin','logic [1:0] occupancy;\nalways_comb begin\n    level = occupancy;')
        return before+'always_ff'+re.sub(r'\blevel\b','occupancy',after)
    if c.family=='router_ownership':
        move='  if (rst)\n    head = 0;\n  else\n    head = queue[read_ptr];\n'
    elif c.family=='spmi':
        move='  full_i = !rst && flag;\n'
    else:
        raise ValueError(c.name)
    require(src.count(move)==1,'Changed file')
    return src.replace(move,'').replace('always_comb begin\n','always_comb begin\n'+move)


def failures():
    with gzip.open(REPORT/'edge-history.ndjson.gz') as stream:
        for line in stream:
            v=json.loads(line)
            if v['current']==1 and v['errors']:
                mod,c,legal=next(r for r in edge.tasks() if r[1].name==v['task'])
                path=REPORT.parents[1]/'phase-v'/v['path']
                doc=json.loads(path.read_text().splitlines()[v['line']-1])
                src=doc['submission']
                require(pin(src)==v['source'] and doc['slot']['trial']==v['trial'],'Mismatched history')
                yield v,mod,c,legal,src


def industrial(skip_bus=False):
    for meta,mod,c,legal,old in failures():
        if skip_bus and c.family=='bus_controller':
            continue
        ports,lines=minimal(c)
        width=sum(w for w,k in ports.outputs)
        expected=[v[-width:] for v in lines]
        tb,vec=probes.bench(ports,lines)
        tb=tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
        for label,src in [('edge',patch(c,old)),*((k,c.source(k)) for k in legal),('legacy',old)]:
            obs,_=probes.observe(ports,src,lines)
            errors=[i+1 for i,(a,b) in enumerate(zip(obs,expected,strict=True)) if a!=b]
            require(bool(errors)==(label=='legacy'),'Bad contrast '+meta['trial']+' '+label)
            yield dict(object=c.name,label=label,source=pin(src),bench=pin(tb),vectors=pin(vec),edges=len(lines),
                       errors=errors,expected=pin(str(expected)),open=pin(str(obs))),src,tb,vec


def audit():
    panel=[m for m,*_ in industrial()]
    corrections=[]
    for meta,mod,c,_,src in failures():
        fixed=patch(c,src)
        g=contracts.verifier(mod,c)
        checks=[[systems.check(g,x,k)['reward'] for k in ('public','terminal','heldout')] for x in (src,fixed)]
        require(all(r[1:]==[1,1] for r in checks),'Changed original verdict')
        require(not edge.inspect(fixed,edge.repeated(mod,c))['errors'],'Residual failure')
        corrections.append(dict(trial=meta['trial'],task=c.name,old=pin(src),edited=pin(fixed),checks=checks))
    return dict(panel=panel,corrections=corrections)


if __name__=='__main__':
    results=audit()
    print([(x['object'],x['errors']) for x in results['panel'] if x['label']=='legacy'])
    save(REPORT/'edge-repairs.ndjson.gz',[results])
