"""Cross-compiler review of historical positives, separate from functional withdrawals."""
from collections import Counter
import gzip
import json
from pathlib import Path
from . import feedback,repeat_edges as edge,probes
from .holdout import REPORT
from research.phase_vi.assets import require,pin

RISK={'BLKANDNBLK','MULTIDRIVEN','MULTIDRIVENPROC','ALWCOMBORDER','UNOPTFLAT','LATCH'}


def flags(root):
    from research.phase_v import registry
    known={x['trial']:x for x in registry.query(latest=True)}
    with feedback.database(root,'inventory.db') as db,feedback.database(root,'tool1.db') as tools:
        signals={}
        for sha,doc in tools.execute("select sha,result from evidence where scope='module'"):
            v=json.loads(doc)['vl']
            tags={t for t,j in v['issues']}
            if tags&RISK:
                signals[sha]=dict(sha=sha,tags=sorted(tags),accepted=v['status']=='accepted')
        for sha,key,stage,trial,task in db.execute(
                "select sha,id,stage,trial,task from session join revision using(id) where kind='submission' and reward=1"):
            if sha in signals:
                current=known[trial]['current_reward'] if stage=='phase-v' else None
                yield dict(signals[sha],trial=trial,stage=stage,task=task,current=current)


def wave():
    with gzip.open(REPORT/'risk-flags.ndjson.gz') as f:
        marked={r['sha'] for r in map(json.loads,f)}
    with gzip.open(REPORT/'edge-repairs.ndjson.gz') as f:
        marked-=set(v['old'] for v in json.load(f)['corrections'])
    catalog={c.name:(m,c,legal) for m,c,legal in edge.tasks()}
    seen=set()
    for v,src in edge.history():
        if v['source'] not in marked:
            continue
        mod,c,legal=catalog[v['task']]
        ports,lines,width,n=edge.repeated(mod,c)
        lines=lines[:384]
        tb,vec=probes.bench(ports,lines)
        tb=tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
        candidates=[('flag',src)]
        if c.name not in seen:
            candidates.insert(0,('reference',c.source(legal[0])))
        seen.add(c.name)
        for label,text in candidates:
            obs,_=probes.observe(ports,text,lines)
            expected=[r[-width:] for r in lines]
            yield dict(object=c.name,label=label,source=pin(text),bench=pin(tb),vectors=pin(vec),
                       edges=len(lines),errors=sum(a!=b for a,b in zip(obs,expected,strict=True)),
                       expected=pin(str(expected)),open=pin(str(obs))),text,tb,vec


def review(get,validate):
    selected=get('risk-flags.ndjson.gz')
    accepted=get('risk-vcs.ndjson.gz')
    refused=get('risk-rejection.ndjson.gz')
    expected={r['source'] for r in get('edge-history.ndjson.gz')}
    in_scope={x['sha'] for x in selected}&expected
    minimal,=get('edge-repairs.ndjson.gz')
    withdrawn={r['old'] for r in minimal['corrections']}
    require(withdrawn<=in_scope and
            {x['source'] for x in accepted+refused if x['label']=='flag'}==in_scope-withdrawn,
            'Lost a flagged file')
    require(len(accepted)+len(refused)==len({x['source'] for x in accepted+refused})==43,
            'Missing industrial decisions')
    require(all(x['industrial']==x['open'] for x in accepted) and
            all(x['code'] and x['reason']=='incompatible_procedural_drivers' and
                x['label']=='flag' for x in refused),'Unexpected result')
    if validate:
        simulated=list(wave())
        require(len(simulated)==len(accepted)+len(refused),'Unexpected coverage')
        for m,*_ in simulated:
            r,=[item for item in accepted+refused if item['source']==m['source']]
            require(all(r[k]==v for k,v in m.items()),'Input drift')
    return dict(screened_flags=len(selected),inside=len(in_scope),outside=len(selected)-len(in_scope),
                references=sum(x['label']=='reference' for x in accepted),
                compiled=sum(x['label']=='flag' for x in accepted),refused=len(refused))
