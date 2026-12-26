"""First binary fixed-point violation over a real public sequence. Never change a reward."""
from collections import Counter
import re
from types import SimpleNamespace
import os
from . import feedback,completion,probes,systems,contracts
from .holdout import REPORT
from research.phase_vi.assets import pin,require
from ..archive import save


def cut(text,dst):
    row=systems.statement(text,dst)
    require(row in text and text.count(row)==1,'Ambiguous driver')
    src=text.replace('module target(','module target(input wire guess, output wire demand,',1)
    return src.replace(row,row.replace('assign '+dst,'assign demand',1)+'\nassign '+dst+' = guess;')


def panel(c,rows):
    ports=SimpleNamespace(inputs=[(1,'guess')]+c.inputs,outputs=[(1,'demand')]+c.outputs)
    ow=sum(w for w,k in c.outputs)
    iw=sum(w for w,k in c.inputs)
    tb,memory=probes.bench(ports,['0'+v+'0' for v in rows])
    old='u=stream[i]; #3; $display("READ %b",v); #2; clk=1; #3; clk=0;'
    require(old in tb and rows[0][0]=='1','Testbench changed')
    # Try 0 and 1 without a clock edge. On a unique solution, demand(0)
    # equals demand(1) and gives the only consistent value for this edge.
    logic=f"""u=stream[i]; #3; zero=v[{ow}];
 u[{iw}]=1; #3; one=v[{ow}];
 $display("READ %b%b",zero,one);
 if (zero !== one || (^zero) === 1'bx) $finish;
 u[{iw}]=zero; #3; clk=1; #3; clk=0;"""
    return tb.replace(old,logic).replace('reg clk;','reg clk, zero, one;'),memory


def run(tb,mem,src):
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from research.phase_vi.screen import command
    iv=Path(os.environ['IV']).resolve()
    with TemporaryDirectory() as d:
        p=Path(d)
        (p/'top.sv').write_text(tb)
        (p/'dut.sv').write_text(src)
        (p/'inputs').write_text(mem)
        env=dict(PATH=os.defpath,TMPDIR=d)
        rc,_,_=command([iv/'bin/iverilog','-B',iv/'lib/ivl','-g2012','-s','test','-o','sim',
                        'top.sv','dut.sv'],env,d,10)
        require(not rc,'Cut did not compile')
        rc,log,_=command([iv/'bin/vvp','-M',iv/'lib/ivl','sim'],env,d,10)
    values=re.findall(r'^READ ([01xz]{2})$',log,re.M)
    require(not rc and values and all(v in ('00','11') for v in values[:-1]),'No evidence')
    verdict={'10':'no_solution','01':'two_solutions','00':'unique_prefix','11':'unique_prefix'}
    result=verdict.get(values[-1],'unknown')
    require(result!='unique_prefix' or len(values)==len(mem.splitlines()),'Truncated trace')
    return dict(status=result,edges=len(values),last=values[-1],trace=pin(str(values)))


def inspect(get):
    control,=get('rebuild-control.ndjson.gz')
    pool={t['id']:(t,c,s) for part,t,c,s,_ in completion.rows(control) if part=='test'}
    for runrow in get('holes.ndjson.gz'):
        for g,y in zip(runrow['grade']['rows'],runrow['result']['rows'],strict=True):
            t,c,s=pool[g['id']]
            text=completion.insert(s,t['ports'],y['text'])
            if not text or g['category']=='compile_error':
                continue
            loop=feedback.cycle(text)
            if not loop and g['category']!='inconclusive':
                continue
            record=dict(run=runrow['run'],id=g['id'],sha=pin(text),original=g['category'])
            require(record['sha']==g['source'],'Changed program')
            info=feedback.scc(text)
            record.update(scc=info['count'])
            if not info['count']:
                yield dict(record,status='unresolved_structure')
                continue
            for dst in t['ports']:
                if dst not in loop or not re.search(r'\b(?:wire|logic|reg)\s+(?:\w+\s*,\s*)*'+dst+r'\b',s):
                    continue
                altered=cut(text,dst)
                if feedback.scc(altered)['count']!=0:
                    continue
                rows=contracts.verifier(t['group'],c).steps.material(c,'public')[1].splitlines()
                tb,mem=panel(c,rows)
                reference=run(tb,mem,cut(s,dst))
                require(reference['status']=='unique_prefix','Invalid control')
                response=run(tb,mem,altered)
                yield dict(record,**response,port=dst,cut=pin(altered),control=reference,vector=pin(mem))
                break
            else:
                yield dict(record,status='no_scalar_cut')


def audit(get,validate):
    rows=get('loop-scan.ndjson.gz')
    expected={(s['run'],r['id']) for s in get('holes.ndjson.gz') for r in s['grade']['rows']
              if r['category']=='inconclusive'}
    require({(v['run'],v['id']) for v in rows if v['original']=='inconclusive'}==expected,'Omitted case')
    if validate and os.environ.get('YS'):
        require(rows==list(inspect(get)),'Cut changed')
    return dict(status=dict(Counter(r['status'] for r in rows)),
                timeouts=[r for r in rows if r['original']=='inconclusive'])


if __name__=='__main__':
    from .qualification import files
    docs=list(inspect(lambda name:files(name.removesuffix('.ndjson.gz'))))
    print([(r['id'],r['status'],r.get('edges')) for r in docs])
    save(REPORT/'loop-scan.ndjson.gz',docs)


def wave():
    from .qualification import files
    pool={t['id']:(t,c,s) for part,t,c,s,_ in completion.rows(files('rebuild-control')[0]) if part=='test'}
    texts={(s['run'],r['id']):r['text'] for s in files('holes') for r in s['result']['rows']}
    used=set()
    for case in files('loop-scan'):
        if case['original']!='inconclusive':
            continue
        t,c,ref=pool[case['id']]
        candidate=completion.insert(ref,t['ports'],texts[case['run'],case['id']])
        require(pin(candidate)==case['sha'],'Wrong parent')
        rows=contracts.verifier(t['group'],c).steps.material(c,'public')[1].splitlines()
        tb,mem=panel(c,rows)
        for label,src,doc in [('candidate',candidate,case),('control',ref,case['control'])]:
            altered=cut(src,case['port'])
            key=(pin(altered),pin(tb),pin(mem))
            if key in used:
                continue
            used.add(key)
            obs=run(tb,mem,altered)
            require(all(doc[k]==v for k,v in obs.items()),'Cut drift')
            harness=tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
            yield dict(object=c.name,label=label,source=pin(altered),bench=pin(harness),vectors=pin(mem),
                       edges=obs['edges'],open=obs['trace'],status=obs['status']),altered,harness,mem


def compare(receipts,validate):
    require(len(receipts)==5 and all(r['open']==r['industrial'] for r in receipts),'Cut disagreement')
    if validate:
        for (meta,*_),r in zip(wave(),receipts,strict=True):
            require(all(r[k]==v for k,v in meta.items()),'Stimulus drift')
    return dict(Counter(r['status'] for r in receipts))
