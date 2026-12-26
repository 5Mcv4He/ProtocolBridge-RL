"""Reconstruct a stratified pin-level sample independently of receipt content."""
from collections import Counter
import sys
from research.phase_vi.assets import pin,require
from . import wiring,contracts,holdpins,whole,pins,probes,rebuild


def selected(series,get):
    fresh=series=='holdpins'
    require(fresh or series=='wiring','Unknown panel')
    panel=holdpins.data() if fresh else wiring.dataset()[1]
    items={}
    for k in ([series] if fresh else [series,'transferpin']):
        for run in get(k+'.ndjson.gz'):
            for t,g,y in zip(panel['test'],run['grade']['rows'],run['result']['rows'],strict=True):
                text=y['text'].strip()
                require(t['id']==g['id']==y['id'] and pin(text)==g['source'],'Unknown response')
                if t['start']==t['desired']:
                    continue
                usable = g.get('category') in ('pass','mismatch') if fresh else 'errors' in g
                if not usable:
                    continue
                label='success' if g['passed'] else 'failure'
                key=t['object'],t.get('inv',0),label
                rank=g['same'],g['exact'],g['source'],t['id'],run['run']
                if key not in items or rank<items[key][0]:
                    items[key]=rank,t,g,text,run['run']
    for (_,_,label),(_,t,g,text,run) in sorted(items.items()):
        yield t,g,text,run,label


def sample(series,get):
    fresh=series=='holdpins'
    starts={} if fresh else wiring.dataset()[2]
    for t,g,text,run,label in selected(series,get):
        obj,desired=t['object'],t['desired']
        if fresh:
            require(whole.permitted(text),'Invalid candidate')
            text=whole.ports.strip_comments(text)
            seq=list(holdpins.stimulus(579403))
            values,_=pins.simulate(text,seq)
            expected=list(holdpins.oracle(obj,seq,desired))
            other=list(holdpins.oracle(obj,seq,1-desired))
            require(other!=expected,'No witness')
            values,expected,other=([format(v,'016b') for v in seq0] for seq0 in (values,expected,other))
            tb=pins.BENCH.replace('N',str(len(seq))).replace('module tb;', 'module monitor;')
            tb=tb.replace('"vec.hex"','"input.mem"').replace('Y %b','READ %b')
            mem=''.join(f'{r*65536+d:05x}\n' for r,d in seq)
            extra=dict(matches_opposite=other==values)
        else:
            m,c,_,_,name=starts[t['id']]
            checked=rebuild.diagnostic(contracts.verifier(m,c),text)
            require(all(v['category'] in ('pass','transition_mismatch') for v in checked),'Invalid response')
            (_,stimuli,w),=[x for x in wiring.panels(m,c,name) if x[0]=='repeat']
            rows=stimuli[desired]
            tb,mem=probes.bench(c,rows)
            tb=tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
            values,_=probes.observe(c,text,rows)
            expected=[r[-w:] for r in rows]
            extra={}
        n=sum(v!=e for v,e in zip(values,expected,strict=True))
        require(fresh or n==g['errors']['repeat'][desired],'Repeat panel drift')
        yield dict(object=obj,label=label,source=pin(text),bench=pin(tb),vectors=pin(mem),
                   run=run,id=t['id'],response=g['source'],changed=not g['same'],expected=pin(str(expected)),
                   edges=len(values),errors=n,open=pin(str(values)),**extra),text,tb,mem


def wave():
    from .qualification import files
    yield from sample(sys.argv[1],lambda name:files(name.removesuffix('.ndjson.gz')))


def audit(series,get,validate):
    rows=get(series+'-vcs.ndjson.gz')
    if validate:
        for (meta,*_),r in zip(sample(series,get),rows,strict=True):
            require(all(r[k]==v for k,v in meta.items()),'Wrong candidate or replay')
    keys=[(t['id'],g['source'],run,label) for t,g,_,run,label in selected(series,get)]
    require(keys==[(r['id'],r['response'],r['run'],r['label']) for r in rows],'Wrong sample')
    stats=Counter()
    for r in rows:
        stats.update(jobs=1,agreed=r['open']==r['industrial'],changed=r['changed'],
                     passed_original=r['label']=='success',passed_replay=r['errors']==0,
                     lost=r['label']=='success' and r['errors']>0,
                     opposite=r.get('matches_opposite',False))
        require((r['errors']==0)==(r['expected']==r['open']),'Bad replay label')
    return dict(stats)
