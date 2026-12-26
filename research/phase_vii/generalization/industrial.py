"""Risk-based model-patch sample. Regenerate safe source, bench and independent expectation."""
import re
from collections import defaultdict
from . import systems,paired,probes,judge
from research.phase_vi.assets import pin,require


def sample(runs,change,dual,external=False):
    from .changes import material
    test,collection,sites=material(dual,external)
    flags={(x['run'],x['id']):x for x in change['records']}
    grouped=defaultdict(list)
    for run in runs:
        grades=run['grade']['rows' if dual else 'single']
        for t,out,g in zip(test,run['result']['rows'],grades,strict=True):
            key=run['run'],t['id']
            if key not in flags:
                continue
            x=flags[key]
            tag='success' if x['after']==0 else 'regression' if x['first_fixed'] and x['added'] else 'failure'
            grouped[t['object'],tag].append((x['previous']==x['current'],g.get('exact',False),
                key,out['text'],g.get('sha',g.get('source'))))
    for _,c,g,legal in collection():
        source=c.source(legal[0])
        lines=g.steps.material(c,'heldout')[1].splitlines()
        alternate,_=probes.observe(c,c.source(legal[1]),lines)
        require(all(a.endswith(b) for a,b in zip(lines,alternate,strict=True)),'Wrong reference')
        tb,vec=probes.bench(c,lines)
        tb=tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
        seen=set()
        for key in ('success','regression','failure'):
            items=grouped[c.family,key]
            if not items:
                continue
            _,_,(name,tid),raw,sha=min(items)
            if sha in seen:
                continue
            seen.add(sha)
            row,=[t for t in test if t['id']==tid]
            ports=[s[0] for s in sites[c.family]] if dual else [row['signal']]
            patches=paired.extract(raw,ports,source) if dual else [raw.strip()]
            src=source
            for d,patch in zip(ports,patches,strict=True):
                require(judge.allowed(patch,d,source),'Invalid model output')
                src=src.replace(systems.statement(source,d),patch)
            require(pin(src)==sha,'Candidate identity mismatch')
            observed,_=probes.observe(c,src,lines)
            errors=sum(a!=b for a,b in zip(observed,alternate,strict=True))
            require(errors==flags[name,tid]['after'],'Unstable simulation')
            yield dict(run=name,id=tid,object=c.family,label=key,source=sha,bench=pin(tb),vectors=pin(vec),
                       edges=len(lines),errors=errors,expected=pin(str(alternate)),open=pin(str(observed))),src,tb,vec


def waveform(log,n):
    rows=re.findall(r'^READ ([01zx]+)$',log,re.M)
    require(len(rows)==n,'Missing samples')
    return pin(str(rows))
