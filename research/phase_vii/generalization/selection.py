"""Do improvements in binding field names rescue real candidate pairs?

Input construction uses only the public probe and display. Rejoin the withheld
outcomes at reporting time, never while choosing or displaying the probe.
"""
from collections import Counter,defaultdict
from random import Random
from pathlib import Path
import sys
from . import novel,pins
from ..archive import load
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import write


def fresh():
    rng=Random(513)
    records=[]
    used={tuple(sorted(x['pair'])) for k in ('wave','transfer') for x in load(k)}
    for name,d in novel.DEVICES.items():
        # Independent public input stream. No terminal seed is used.
        seq=[(1,0)]
        for length in range(256,280):
            seq+=[(0,1)]*length+[(0,0)]
        seq.extend((int(k%129==0),rng.randrange(65536)) for k in range(2048))
        tr=[]
        for i,expr in enumerate(d.logic):
            y,_=pins.simulate(d.body(expr),seq)
            require(y==list(novel.oracle(name,seq,i)),'Public sampling error')
            tr.append(y)
        hits=0
        for j,(a,b) in enumerate(zip(*tr,strict=True)):
            key=tuple(sorted([a,b]))
            if a==b or key in used:
                continue
            used.add(key)
            for sample in (a,b):
                records.append(dict(object=name,hit=dict(read=[a,b],sample=sample,edge=j),
                                    inputs=pin(str(seq))))
            hits+=1
            if hits==6:
                break
        require(hits==6,'Insufficient fresh cases')
    return records


def data(panels,public):
    seen={tuple(sorted(x['pair'])) for k in ('wave','transfer') for x in load(k)}
    seen.update(tuple(sorted(v['hit']['read'])) for v in public)
    rng=Random(572)
    batches=defaultdict(list)
    for series,panel in [*sorted(panels.items()),('fresh',public)]:
        for i,p in enumerate(panel):
            if p.get('status','query')!='query':
                continue
            hit=p['hit']
            ordered=hit['read']
            target=ordered.index(hit['sample'])
            displays=[('raw',list(map(str,ordered)))]
            if series!='fresh':
                alias=None
                while alias is None or tuple(sorted(alias)) in seen:
                    alias=rng.sample(range(256),2)
                seen.add(tuple(sorted(alias)))
                displays.append(('alias',[f'{v:03}' for v in alias]))
            else:
                displays.append(('decimal',[f'{v:03}' for v in ordered]))
            for view,values in displays:
                for swap in [0,1]:
                    a,b=values[::1-2*swap]
                    for flip in [0,1]:
                        value=values[target^flip]
                        for layout,line in [
                                ('regular',f'Predicted RTL output byte: B={b} A={a}. Measured: {value}.'),
                                ('novel',f'Bus logs: port B -> {b} port A -> {a}. Captured {value}.')]:
                            text=(f"Test {hit['edge']:04}. "+line+' Which revision matches? Answer A or B.')
                            batches[f'{series}/{view}/{layout}'].append(dict(
                                text=text,truth=target^flip^swap,idx=i,object=p['object'],flip=flip,swap=swap))
    return dict(test=dict(batches))


def evaluate(runs,panels,public,parents,candidates,validate):
    from .review import model,check_scores
    if validate:
        require(public==fresh(),'Unstable public sample')
    doc=data(panels,public)
    known={r['run']:r['result'] for r in parents}
    grades={s:{r['run']:{y['id']:y['passed'] for y in r['grade']['rows']} for r in v}
            for s,v in candidates.items()}
    result={}
    for r in runs:
        x=model(r,{'selection.json':doc},'reread')
        cfg=x['config']
        prev=known[cfg['parent']]
        require(cfg['adapter']==prev['adapter'] and x['weights']==prev['weights'] and
                r['run']=='select-'+cfg['parent'],'Wrong parent')
        results={}
        for mode,items in doc['test'].items():
            series=mode.split('/')[0]
            scores=check_scores(items,x['scores'][mode])
            pairs=defaultdict(list)
            designs=defaultdict(Counter)
            for t,good in zip(items,scores,strict=True):
                pairs[t['idx']].append(good)
                if t['flip']:
                    continue
                obs=designs[t['object']]
                obs.update(n=1,correct=good)
                if series!='fresh':
                    p=panels[series][t['idx']]
                    y=[grades[series][f"{series}-{p['seed']}-{a}"][p['id']] for a in ('constant','joint')]
                    label=t['truth']^t['swap']
                    obs.update(oracle=y[label],passed=y[label^int(not good)])
            total=Counter()
            for v in designs.values():
                total.update(v)
            require(all(len(z)==4 for z in pairs.values()),'Missing counterfactual')
            results[mode]=dict(total=dict(total),by_object=dict(designs),
                       unique=len({t['text'] for t in items}),pairs=len(pairs),
                       all_four=sum(all(z) for z in pairs.values()))
        result[r['run']]=results
    require(len(result)==len(runs)==4,'Incomplete study')
    return result


if __name__=='__main__':
    from .holdout import REPORT
    import gzip,json
    g=Path(sys.argv[1])
    panels={k:list(map(json.loads,gzip.open(REPORT/(k+'-panel.ndjson.gz')))) for k in ['twin','other']}
    items=fresh()
    x=data(panels,items)
    write(g/'selection-check.json',items)
    write(g/'selection.json',x)
    print({k:len(v) for k,v in x['test'].items()})
