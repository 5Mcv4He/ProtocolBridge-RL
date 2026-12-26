"""Disentangle a masked end-of-word parity fault from framing and parity convention."""
from collections import Counter
from itertools import combinations
from random import Random
import gzip,json
from . import systems,contracts,probes,wait_audit as audit
from .holdout import REPORT
from research.phase_vi.assets import require,pin
from ..archive import save

PARENT='0b87c1072608bd34c3e2fe6313f7e190fc3f44b573b1197777169d089612c94e'


def candidates(history):
    events=history['events']
    known=history['files']
    done=set()
    for e in events:
        k=e['submitted']
        if not k or k in done or known[k]['public']!='pass':
            continue
        path=REPORT.parents[1]/'phase-v/capture/sessions'/e['batch']/'records.jsonl'
        row=path.read_text().splitlines()[e['index']]
        require(pin(row)==e['record'],'Wrong historical submission')
        src=json.loads(row)['submission']
        require(pin(src)==known[k]['artifact'],'Wrong file')
        done.add(k)
        yield k,src


def variants(src):
    prefix="(offset == 6'd33)"
    require(src.count(prefix)==1 and pin(src)==PARENT,'Unknown parent')
    yield 'original',src
    for hi in (34,35,36):
        yield 'through_'+str(hi),src.replace(prefix,f"((offset >= 6'd33) && (offset <= 6'd{hi}))")
    yield 'shifted',src.replace(prefix,"((offset >= 6'd34) && (offset <= 6'd37))")


def tests(c):
    from types import SimpleNamespace
    inputs=[]
    cases=[]
    rng=Random(36079)
    mask=(1<<32)-1
    words=[('zero',0),('all',mask)]
    words+=[('single',1<<i) for i in range(32)]
    words+=[('pair',(1<<i)|(1<<j)) for i,j in combinations(range(32),2)]
    words+=[('complement',mask^(1<<i)) for i in range(32)]
    words+=[('random',rng.getrandbits(32)) for _ in range(64)]
    for kind,word in words:
        for fault in [False,True]:
            seq=list(audit.frame(c.mode,1,'parity' if fault else None,word))
            # Independent frame-end expectation. No code shared with candidate parity path.
            for j,(u,v) in enumerate(seq):
                final=j==len(seq)-1
                spec=(1<<34 | ((1<<32) if fault else word)) if final else 0
                require(v==spec,'Oracle disagreement')
                text=''.join(map(str,u))
                inputs.append(text+format(spec,'035b')+('0' if c.observer else ''))
            cases.append((kind,word,fault))
    interface=(SimpleNamespace(inputs=c.inputs+[(w,'got_'+n) for w,n in c.outputs],outputs=[(1,'bad')])
               if c.observer else c)
    return inputs,cases,interface


def measure(c,src,source):
    grid,cases,ports=source
    got,_=probes.observe(ports,src,grid)
    width=1 if c.observer else 35
    errors={i//40 for i,(x,y) in enumerate(zip(got,grid,strict=True)) if x!=y[-width:]}
    singles=sorted({cases[i][1].bit_length()-1 for i in errors if cases[i][0]=='single'})
    return dict(source=pin(src),cases=len(cases),bad=len(errors),bad_bits=singles,trace=pin(str(got)),
                types=dict(Counter(cases[i][0] for i in errors)))


def study(history):
    devices={c.name:c for c in audit.design.objects()}
    grid={}
    jobs={}
    edits={}
    for k,src in candidates(history):
        c=devices[k.split('/')[0]]
        if c.name not in grid:
            grid[c.name]=tests(c)
            for kind in audit.design.LEGAL:
                require(not measure(c,c.source(kind),grid[c.name])['bad'],'Legal mismatch')
        jobs[k]=measure(c,src,grid[c.name])
        if pin(src)!=PARENT:
            continue
        g=contracts.verifier('read_collector',c)
        for mode,text in variants(src):
            results=[systems.check(g,text,key) for key in ('public','terminal','heldout')]
            require(all(x['category'] in ('pass','transition_mismatch') for x in results),'Unexecutable')
            edits[mode]=dict(original_grids=[x['reward'] for x in results],**measure(c,text,grid[c.name]))
    require(len(edits)==5 and len(jobs)==9,'Unknown corpus')
    return dict(history=jobs,interventions=edits)


if __name__=='__main__':
    orig,=map(json.loads,gzip.open(REPORT/'return.ndjson.gz'))
    result=study(orig['history'])
    for name,r in result['interventions'].items():
        print(name,r['bad_bits'],r['bad'],r['original_grids'],r['types'])
    print('history',sum(v['bad']>0 for v in result['history'].values()))
    save(REPORT/'parity.ndjson.gz',[result])


def panel(history):
    """Publicly reconstructable single-bit localization subset. Both parity polarities."""
    key,src=next((k,s) for k,s in candidates(history) if pin(s)==PARENT)
    c=next(c for c in audit.design.objects() if c.name==key.split('/')[0])
    lines,cases,ports=tests(c)
    rows=[line for i,line in enumerate(lines) if cases[i//40][0] in ('single','zero','all')]
    require(len(rows)==68*40 and not c.observer,'Unexpected frame set')
    tb,vec=probes.bench(ports,rows)
    tb=tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
    expected=[line[-35:] for line in rows]
    items=[('legal_'+str(i),c.source(k)) for i,k in enumerate(audit.design.LEGAL)]
    for label,text in [*items,*variants(src)]:
        obs,_=probes.observe(ports,text,rows)
        errors=sum(a!=b for a,b in zip(obs,expected,strict=True))
        require((errors==0)==(label.startswith('legal_') or label=='through_36'),'Wrong contrast')
        yield dict(object=c.name,label=label,source=pin(text),bench=pin(tb),vectors=pin(vec),
                   edges=len(rows),errors=errors,expected=pin(str(expected)),open=pin(str(obs))),text,tb,vec


def compare(history,records,validate):
    require(len(records)==len(audit.design.LEGAL)+5,'Missing checks')
    if validate:
        for (meta,*_),rec in zip(panel(history),records,strict=True):
            require(all(rec[k]==v for k,v in meta.items()),'Changed contrast')
    require(all(r['open']==r['industrial'] for r in records),'Simulator difference')
    return dict(edges_each=records[0]['edges'],jobs=len(records),
                wrong_cycles={r['label']:r['errors'] for r in records},
                seconds=round(sum(r['build_s']+r['simulation_s'] for r in records),3))
