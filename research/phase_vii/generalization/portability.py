"""Translation and event consistency only. These generated pins are not protocol oracles."""
from types import SimpleNamespace
from pathlib import Path
from random import Random
import re
import sys
from . import qualification as q, order_probe, feedback, probes
from .holdout import REPORT
from research.phase_vi.assets import require,pin
from research.phase_vi.screen import eligible,strip_comments
from ..archive import save


def sources(db):
    previous={r['source'] for r in q.files('edge-history')}
    for rec in q.files('risk-flags'):
        if rec['sha'] in previous:
            continue
        (path,line,step),=db.execute("select locator,line,step from session join revision using(id) "
                    "where trial=? and sha=? and kind='submission'",(rec['trial'],rec['sha']))
        yield dict(**rec,path=path,line=line,step=step,kind='submission')


def ports(src):
    header=strip_comments(src).split(';',1)[0]
    m=re.fullmatch(r'\s*module\s+(\w+)\s*\((.*)\)\s*',header,re.S)
    require(m is not None,'Unsupported header')
    fields={'input':[],'output':[]}
    side=None
    for word in m[2].split(','):
        match=re.fullmatch(r'(?:(input|output)\s+(?:(?:logic|wire|reg)\s+)?(?:\[(\d+):0\]\s*)?)?(\w+)',word.strip())
        require(match is not None,'Unsupported port')
        if match[1]:
            side=match[1]
            width=1+int(match[2] or 0)
        fields[side].append((width,match[3]))
    require(fields['input'][0]==(1,'clk') and fields['input'][1][1] in ('rst','rst_n'),'Reset location')
    return m[1],SimpleNamespace(inputs=fields['input'][1:],outputs=fields['output'])


def wave():
    for row in q.files('additional-risk'):
        src=order_probe.lookup(row)
        require(pin(src)==row['sha'] and eligible(src)=='module','Invalid historical module')
        label,port=ports(src)
        rng=Random(892)
        n=sum(w for w,k in port.outputs)
        lines=[]
        for j in range(768):
            reset=(j%97==0)
            bits=[str(int(reset ^ (port.inputs[0][1]=='rst_n')))]
            for w,name in port.inputs[1:]:
                bits.append(format(rng.randrange(1<<w),'0'+str(w)+'b'))
            lines.append(''.join(bits)+'0'*n)
        tb,vec=probes.bench(port,lines)
        tb=tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
        tb=tb.replace('target dut(',label+' dut(')
        obs,_=probes.observe(port,src,lines,unit=label)
        yield dict(object=row['task'],label=row['stage'],source=pin(src),bench=pin(tb),vectors=pin(vec),
                   edges=len(lines),unknown=sum(not set(v)<=set('01') for v in obs),
                   open=pin(str(obs))),src,tb,vec


if __name__=='__main__':
    with feedback.database(Path(sys.argv[1]),'inventory.db') as db:
        rows=list(sources(db))
    require(len(rows)==9,'Changed record set')
    save(REPORT/'additional-risk.ndjson.gz',rows)


def audit(get,validate):
    sources=get('additional-risk.ndjson.gz')
    items=get('additional-vcs.ndjson.gz')
    marked={r['sha'] for r in get('risk-flags.ndjson.gz')}
    done={r['source'] for r in get('edge-history.ndjson.gz')}
    require(len(items)==len(sources)==9 and {v['source'] for v in items}==
            {v['sha'] for v in sources}==marked-done,'Incomplete residual panel')
    require(all(pin(order_probe.lookup(v))==v['sha'] for v in sources),'Source drift')
    if validate:
        for (meta,*_),old in zip(wave(),items,strict=True):
            require(all(old[k]==v for k,v in meta.items()),'Trace drift')
    return dict(jobs=len(items),agree=sum(r['open']==r['industrial'] for r in items),
                edges=sum(r['edges'] for r in items),unknown=sum(r['unknown'] for r in items))
