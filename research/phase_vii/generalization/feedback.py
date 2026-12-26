"""Structural triage only. A continuous-assignment cycle need not oscillate."""
import collections
import gzip
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory
from graphlib import CycleError,TopologicalSorter
from research.phase_vi.screen import strip_comments,eligible
from research.phase_vi.cones import yosys
from research.phase_vi.assets import require,pin
from .holdout import REPORT
from ..archive import save

QUERY="""select sha, max(kind='submission'), max(kind='edit'),max(kind='submission' and reward=1)
from session join revision using(id) where filename glob '*.sv' or filename glob '*.v'
group by sha order by sha"""


def cycle(text):
    names=collections.defaultdict(set)
    for name,body in re.findall(r'\b(?:assign|wire(?:\s*\[[^;\]]+\])?)\s+(\w+)\s*=\s*([^;]+);',strip_comments(text)):
        names[name].update(re.findall(r'\b[A-Za-z_]\w*',body))
    try:
        tuple(TopologicalSorter({a:sorted(b-{a}) for a,b in names.items()}).static_order())
        return []
    except CycleError as exc:
        return exc.args[1]


def database(root,name):
    return sqlite3.connect((root/name).resolve().as_uri()+'?mode=ro',uri=True)


def inventory(root):
    with database(root,'inventory.db') as db,database(root,'tool1.db') as tools:
        stats=collections.Counter()
        flags=[]
        universe=[]
        for key,submitted,edited,success in db.execute(QUERY):
            universe.append(key)
            stats.update(files=1,final=submitted,edited=edited,positive=success or 0)
            scope,log=tools.execute('select scope,result from evidence where sha=?',(key,)).fetchone()
            if scope!='module':
                stats[scope]+=1
                continue
            src,=db.execute('select content from blob where sha=?',(key,)).fetchone()
            require(pin(src)==key and eligible(src)==scope,'Version mismatch')
            graph=cycle(src)
            doc=json.loads(log)
            issue=any(label=='UNOPTFLAT' for label,line in doc['vl']['issues'])
            stats.update(module=1,graph=int(bool(graph)),unoptflat=issue,both=bool(graph and issue))
            if graph or issue:
                flags.append(dict(sha=key,submitted=submitted,edited=edited,positive=success,
                    cycle=len(graph[:-1]),lint=issue,compiled=doc['iv']['status']=='accepted'))
    return dict(panel=pin(str(universe)),stats=stats,candidates=flags)


def scc(src):
    require(eligible(src)=='module','Unsafe candidate')
    with TemporaryDirectory() as td:
        (Path(td)/'top.sv').write_text(strip_comments(src))
        rc,log,seconds=yosys(td,'read_verilog -sv top.sv; hierarchy -auto-top; proc; opt_clean; scc')
    found=re.findall(r'Found (\d+) SCCs?\b',log)
    return dict(count=int(found[-1]) if not rc and found else None,seconds=seconds,
                status='ok' if not rc and found else 'unresolved',code=rc)


if __name__=='__main__':
    root=Path(sys.argv[1])
    target=Path(sys.argv[2])
    result=inventory(root)
    with target.open('x') as f:
        json.dump(result,f,sort_keys=True)
    print(result['stats'],len(result['candidates']),sum(a['compiled'] for a in result['candidates']))


def panel(root,report):
    marked={r['sha'] for r in report['candidates']}
    with database(root,'inventory.db') as db,database(root,'tool1.db') as tools:
        unmarked=[s for s, in tools.execute("select sha from evidence where scope='module'") if s not in marked]
        controls=set(sorted(unmarked,key=lambda s:pin('H30-control-v1'+s))[:len(marked)])
        items=list(report['candidates'])
        for key,submitted,edited,success in db.execute(QUERY):
            if key in controls:
                raw=tools.execute('select result from evidence where sha=?',(key,)).fetchone()[0]
                items.append(dict(sha=key,submitted=submitted,edited=edited,positive=success,
                    cycle=0,lint=False,compiled=json.loads(raw)['iv']['status']=='accepted'))
        require(len(items)==2*len(marked),'Ledger mismatch')
        for row in items:
            src,=db.execute('select content from blob where sha=?',(row['sha'],)).fetchone()
            require(pin(src)==row['sha'],'File drift')
            yield row,src


def replay(root,report,path):
    seen={}
    if path.exists():
        for line in path.read_text().splitlines():
            r=json.loads(line)
            seen[r['sha']]=r
    families=collections.defaultdict(set)
    with database(root,'inventory.db') as db:
        for sha,fam in db.execute('select sha,family from revision join session using(id)'):
            if fam:
                families[sha].add(fam)
    with path.open('a') as stream:
        for row,src in panel(root,report):
            if row['sha'] in seen:
                require(all(seen[row['sha']][k]==v for k,v in row.items()),'Queue drift')
                continue
            labels=sorted(families[row['sha']])
            print(json.dumps(dict(**row,**scc(src),families=labels),sort_keys=True),file=stream,flush=True)


def witness(runs):
    """Cut a single wire and try both values. Check every preceding cycle too."""
    from types import SimpleNamespace
    from . import assembly,completion,systems,surgery,probes
    data=next(r for r in runs if r['run']=='assembly-942-bare')
    # UART: reset, accept first byte, offer another. LIN: reset, accepted header,
    # two zero bytes and the correct checksum. Each row is sampled before the edge.
    tasks={'uart_spool':('launch',[(1,0,0,0,0),(0,0,1,9,0),(0,0,1,10,0)]),
           'lin_service':('fault',[(1,0,0,0,0,0),(0,0,0,1,146,0),(0,0,0,0,0,1),
                                  (0,0,0,0,0,1),(0,0,0,0,255,1)])}
    out=[]
    for part,group,obj,c,ref in assembly.labels():
        if part!='test' or obj not in tasks:
            continue
        port,seq=tasks[obj]
        y,=[v for v in data['result']['rows'] if v['id']==c.name+'/frame']
        old=systems.statement(ref,port)
        new=surgery.candidate(y['text'],port)
        trial=completion.insert(ref,[port],new)
        require(trial and cycle(trial),'Missing transplant')
        for source in (ref,trial):
            loop=scc(source)
            require(loop['count']==int(source!=ref),'Wrong structural verdict')
            original=systems.statement(source,port)
            cut=source.replace('module target(','module target(input wire guess,output wire demand,',1)
            cut=cut.replace(original,original.replace('assign '+port,'assign demand',1)+
                            '\nassign '+port+' = guess;')
            interface=SimpleNamespace(inputs=[(1,'guess')]+c.inputs,outputs=[(1,'demand')]+c.outputs)
            response=[]
            for bit in (0,1):
                lines=[]
                for j,values in enumerate(seq):
                    raw=''.join(format(v,'0'+str(w)+'b') for v,(w,k) in zip(values,c.inputs,strict=True))
                    lines.append(str(bit if j==len(seq)-1 else 0)+raw+'0'*sum(w for w,k in interface.outputs))
                obs,_=probes.observe(interface,cut,lines)
                require(all(s[0]=='0' for s in obs[:-1]),'Prior assignment inconsistent')
                response.append(int(obs[-1][0]))
            require(response==([1,0] if source!=ref else [int(obj=='uart_spool')]*2),'Wrong witness')
            out.append(dict(object=obj,source=pin(source),candidate=source!=ref,parent=pin(y['text']),
                            edges=len(seq),demand=response,scc=loop['count'],seconds=loop['seconds']))
    require(len(out)==4,'Incomplete pairs')
    return out


def results(get,validate):
    rows=get('scc.ndjson.gz')
    result,=get('screen.ndjson.gz')
    marked=result['candidates']
    require(len(rows)==len({r['sha'] for r in rows})==2*len(marked),'Unbalanced sample')
    for item,old in zip(rows[:len(marked)],marked,strict=True):
        require(all(item[k]==v for k,v in old.items()),'Selection changed')
    def group(items):
        return dict(n=len(items),loops=sum(bool(x['count']) for x in items),
                    unresolved=sum(x['count'] is None for x in items),
                    finals=sum(x['submitted'] and bool(x['count']) for x in items),
                    families=len({k for x in items if x['count'] for k in x['families']}),
                    seconds=round(sum(x['seconds'] for x in items),3))
    records=get('loop-witness.ndjson.gz')
    if validate and os.environ.get('YS'):
        actual=witness(get('assembly.ndjson.gz'))
        require(all(all(v[k]==r[k] for k in r if k!='seconds') for v,r in zip(actual,records,strict=True)),
                'Counterfactual drift')
    require(len(records)==4 and sum(r['demand']==[1,0] for r in records)==2,'Incomplete cut')
    return dict(screen=result['stats'],flagged=group(rows[:len(marked)]),control=group(rows[len(marked):]),
                cuts=records)
