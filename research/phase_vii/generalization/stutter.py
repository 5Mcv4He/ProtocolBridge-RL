"""Versioned, additive qualification: a clock edge can change outputs with identical inputs."""
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import json
from task_families.clocked_services import design,score
from research.phase_vi.assets import pin,require
from . import probes,systems,contracts
from .holdout import REPORT
from ..archive import save

ORIGINAL='10905754c6da6f5e8a0d5ebb2d20b956cabde322b89f39a958e59f1eaf1cdf18'


def trace(c,noise=0):
    bus=c.family==design.BUS
    if bus:
        reset=(1,0,0,0,0,0,0,0)
        setup=(0,1,0,0,0,0,0,0)
        sample=(0,1,1,1,0,0,0,0)
        inputs=[reset,setup,sample,(*sample[:6],noise,0)]
        expected=[(0,)*5,(0,)*5,(1,0,0,0,0),(0,)*5]
    else:
        reset=(1,0,0,0,0)
        sample=(0,0,1,7,0)
        inputs=[reset,sample,(0,0,1,7+noise,0)]
        expected=[(0,0,0,0,1),(1,0,0,0,1),(1,1,1,0,1)]
    require(list(score.predict(c,inputs))==expected,'Timing model disagreement')
    def pack(ports,values):
        return ''.join(format(v,'0'+str(w)+'b') for (w,_),v in zip(ports,values,strict=True))
    lines=[]
    for keep in ((-2,-1) if c.observer else (None,)):
        for i,(u,y) in enumerate(zip(inputs,expected,strict=True)):
            text=pack(c.inputs,u)
            if c.observer:
                got=expected[keep] if i>=len(inputs)-2 else y
                text+=pack(c.outputs,got)+str(int(got!=y))
            else:
                text+=pack(c.outputs,y)
            lines.append(text)
    ports=SimpleNamespace(inputs=c.inputs+[(w,'got_'+n) for w,n in c.outputs],outputs=[(1,'bad')]) if c.observer else c
    n=sum(w for w,_ in ports.outputs)
    if not noise:
        require(lines[-1][:-n]==lines[-2][:-n] and lines[-1][-n:]!=lines[-2][-n:],'Bad contrast')
    return ports,lines


def verdict(c,src,noise=0):
    ports,lines=trace(c,noise)
    obs,_=probes.observe(ports,src,lines)
    width=sum(w for w,_ in ports.outputs)
    return [i+1 for i,(v,line) in enumerate(zip(obs,lines,strict=True)) if v!=line[-width:]]


def reference_rows():
    base=REPORT.parents[1]
    tasks={c.name:c for c in design.objects()}
    for path in sorted((base/'phase-v').glob('**/records.jsonl')):
        for j,line in enumerate(path.open(),1):
            if not any(n in line for n in tasks):
                continue
            a=json.loads(line)
            t=(a.get('slot') or {}).get('task')
            if t not in tasks or (a.get('terminal') or {}).get('reward')!=1:
                continue
            src=a['submission']
            require(pin(src)==a['terminal']['source_sha256'],'History drift')
            yield dict(path=str(path.relative_to(base)),line=j,sha=pin(src),task=t),tasks[t],src


def audit():
    items=[]
    controls=[]
    for c in design.objects():
        for name in design.LEGAL:
            src=c.source(name)
            require(not verdict(c,src) and not verdict(c,src,1),'False rejection')
            controls.append(dict(task=c.name,source=pin(src)))
    for item,c,src in reference_rows():
        g=contracts.verifier('clocked_services',c)
        require(all(systems.check(g,src,k)['reward']==1 for k in ('terminal','heldout')),'Historical disagreement')
        items.append(dict(item,errors=verdict(c,src),perturbed=verdict(c,src,1)))
    return dict(records=items,controls=controls)


if __name__=='__main__':
    data=audit()
    print(len(data['controls']),len(data['records']),Counter(x['task'] for x in data['records']))
    print([(x['sha'][:10],x['errors'],x['perturbed']) for x in data['records'] if x['errors'] or x['perturbed']][:10])
    save(REPORT/'stutter.ndjson.gz',[data])


def repaired(text):
    """A diagnostic edit for a single frozen file. No credit to the original author."""
    import re
    require(pin(text)==ORIGINAL,'Incorrect patch parent')
    head,tail=text.split('  if (rst) begin')
    body=re.sub(r'(?m)^(\s*(?:pending|write_q|offset|lanes|value|reg0|reg1)) = ',r'\1 <= ',tail)
    return head+'end\n\nalways_ff @(posedge clk) begin\n  if (rst) begin'+body


def industrial():
    item,c,src=next(r for r in reference_rows() if r[0]['sha']==ORIGINAL)
    g=contracts.verifier('clocked_services',c)
    for label,code in [('legacy',src),('edge',repaired(src)),*((k,c.source(k)) for k in design.LEGAL)]:
        require(all(systems.check(g,code,r)['reward']==1 for r in ('terminal','heldout')),'Baseline drift')
        ports,lines=trace(c)
        lines+=trace(c,1)[1]
        obs,_=probes.observe(ports,code,lines)
        expected=[v[-1] for v in lines]
        errors=[i+1 for i,(s,v) in enumerate(zip(obs,expected,strict=True)) if s!=v]
        require(errors==([4,8] if label=='legacy' else []),'Control failed')
        tb,vec=probes.bench(ports,lines)
        tb=tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
        yield dict(object=c.name,label=label,source=pin(code),bench=pin(tb),vectors=pin(vec),edges=len(lines),
                   errors=errors,expected=pin(str(expected)),open=pin(str(obs))),code,tb,vec
