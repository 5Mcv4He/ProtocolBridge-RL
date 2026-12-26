"""Does an off-by-one assignment masked in RTL simulation survive synthesis?"""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from . import bounds,probes,contracts,repeat_edges
from research.phase_vi.assets import pin,require
from research.phase_vi.cones import yosys


def selected(get):
    trials={r['run']:{v['id']:v['text'].strip() for v in r['result']['rows']}
            for r in get('bounds.ndjson.gz')}
    for k,m,c,rule,template in bounds.cases():
        for arm in ('explicit','mixed'):
            name='bounds-712-'+arm
            line=trials[name][k+'/boundary']
            require(bounds.literals.accept(line,rule[2],bounds.D),'Unsafe gate')
            same=line==trials['bounds-942-'+arm][k+'/boundary']
            src=template.replace('@GATE@',line)
            yield dict(id=k,object=c.name,label=arm,replicated=same,source=pin(src)),m,c,src


def synth(src):
    with TemporaryDirectory() as td:
        (Path(td)/'target.sv').write_text(src)
        code,log,seconds=yosys(td,'read_verilog -sv target.sv; synth -top target -noabc; check -assert; write_verilog -noattr out.v')
        require(code==0,'Failed synthesis '+log[-120:])
        return (Path(td)/'out.v').read_text(),seconds


def stats(ports,rows,src):
    w=sum(v for v,_ in ports.outputs)
    obs,_=probes.observe(ports,src,rows)
    expected=[r[-w:] for r in rows]
    diffs=[j for j,(a,b) in enumerate(zip(expected,obs,strict=True)) if a!=b]
    return dict(edges=len(rows),errors=len(diffs),first=min(diffs,default=None),
                expected=pin(str(expected)),open=pin(str(obs)))


def replay(get):
    for meta,m,c,src in selected(get):
        g=contracts.verifier(m,c)
        final,secs=synth(src)
        panels={}
        for role in ('terminal','heldout','repeat'):
            rows=(repeat_edges.repeated(m,c)[1] if role=='repeat' else
                  g.steps.material(c,role)[1].splitlines())
            panels[role]=dict(rtl=stats(c,rows,src),net=stats(c,rows,final))
        yield dict(meta,seconds=secs,panels=panels)


def sample(get):
    for meta,m,c,src in selected(get):
        rows=contracts.verifier(m,c).steps.material(c,'terminal')[1].splitlines()
        tb,vec=probes.bench(c,rows)
        tb=tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
        yield dict(meta,**stats(c,rows,src),bench=pin(tb),vectors=pin(vec)),src,tb,vec


def wave():
    from .qualification import files
    yield from sample(lambda name:files(name.removesuffix('.ndjson.gz')))


if __name__=='__main__':
    from .holdout import REPORT
    from .qualification import files
    from ..archive import save
    evidence=[]
    for r in replay(lambda name:files(name.removesuffix('.ndjson.gz'))):
        print(r['id'],r['label'],r['replicated'],[(v['rtl']['errors'],v['net']['errors'])
              for v in r['panels'].values()],flush=True)
        evidence.append(r)
    save(REPORT/'window-net.ndjson.gz',evidence)


def audit(get,validate):
    from .review import stable
    records=get('window-net.ndjson.gz')
    vcs=get('window-vcs.ndjson.gz')
    if validate:
        require(stable(list(replay(get)))==stable(records),'Synthesis replay drift')
        for (meta,*_),row in zip(sample(get),vcs,strict=True):
            require(all(row[k]==v for k,v in meta.items()),'Changed industrial stimulus')
    out={}
    for (meta,*_),net,ic in zip(selected(get),records,vcs,strict=True):
        require(all(net[k]==ic[k]==v for k,v in meta.items()),'Candidate drift')
        require(all(ic[k]==v for k,v in net['panels']['terminal']['rtl'].items()),'RTL receipt drift')
        b=out.setdefault(ic['label'],Counter())
        panels=list(net['panels'].values())
        b.update(jobs=1,replicated=meta['replicated'],vcs_same=ic['industrial']==ic['open'],
                 net_same=all(v['rtl']['open']==v['net']['open'] for v in panels),
                 rtl_pass=all(not v['rtl']['errors'] for v in panels),
                 net_pass=all(not v['net']['errors'] for v in panels),
                 terminal_edges=ic['edges'],all_edges=sum(v['rtl']['edges'] for v in panels))
    return out
