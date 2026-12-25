"""Resumable offline analysis of archived and incoming single-file RTL."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import sqlite3
from time import monotonic

from .assets import pin, require, schema
from .cones import exhaustive, interface, mapped, strip_comments, yosys
from .factory import Job, candidates, identity, qualify

RISKS={'LATCH','MULTIDRIVEN','BLKANDNBLK','UNOPTFLAT','UNDRIVEN','CASEINCOMPLETE'}


def write(path,data):
    """Fully write before publishing. Accept concurrent identical content, never replace."""
    path.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as d:
        tmp=Path(d)/'record'
        tmp.write_text(json.dumps(data,sort_keys=True,ensure_ascii=False)+'\n')
        try:
            os.link(tmp,path)
        except FileExistsError:
            require(path.read_bytes()==tmp.read_bytes(),'Occupied evidence path')


def read(path):
    return json.loads(path.read_bytes())


def database(path):
    return sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)


def ingest(index,source):
    """One JSON line per independent input with caller-supplied task and lineage.
    External reference eligibility must come from a separate qualification path.
    """
    if not index.exists():
        with sqlite3.connect(index) as empty:
            schema(empty)
    with sqlite3.connect(index.resolve().as_uri()+'?mode=rw',uri=True) as db:
        for line,raw in enumerate(source.read_text().splitlines(),1):
            r=json.loads(raw)
            require(all(isinstance(r[k],str) and r[k].strip() for k in
                    ('id','source','family','lineage','task','spec')), 'Missing provenance')
            ref='intake/'+r['id']
            doc=identity(r)
            old=db.execute('select doc from session where id=?',(ref,)).fetchone()
            if old:
                require(old==(doc,),'Conflicting id')
                continue
            h=pin(r['source'])
            db.execute('insert or ignore into blob values (?,?)',(h,r['source']))
            db.execute('insert into session values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (ref,'intake',r['id'],r['family'],r['task'],pin(r['spec']),r.get('model'),
                        'target.sv',None,1,r['lineage'],None,source.name,line,doc))
            db.execute('insert into revision values (?,?,?,?)',(ref,'submission',1,h))


def diagnose(h,src,flags):
    with TemporaryDirectory() as tmp:
        (Path(tmp)/'unit.sv').write_text(strip_comments(src))
        rc,log,t=yosys(tmp,'read_verilog -sv unit.sv; hierarchy -check -auto-top; proc; opt; scc; check -assert; write_json graph.json')
        m=dict(sha=h,rc=rc,time=t,flags=sorted(flags),log=pin(log))
        if rc==0:
            cells=[c['type'] for mod in read(Path(tmp)/'graph.json')['modules'].values()
                   for c in mod['cells'].values()]
            m['latches']=cells.count('$dlatch')
            m['status']='latch' if m['latches'] else 'accepted'
        elif 'Latch inferred' in log:
            m['status']='latch_rejected'
        elif 'multiple conflicting drivers' in log:
            m['status']='conflict'
        elif 'logic loop' in log:
            m['status']='loop'
        else:
            m['status']='unknown'
        return m


def finite(h,src):
    sig=interface(src)
    if not sig:
        return
    a=exhaustive(src,sig)
    if a['status']=='resolved':
        a.update(mapped(src,sig))
    return dict(a,sha=h,interface=sig)


def analyze(db,tools,out):
    """Prioritize downstream investigations on accepted submissions and new intake."""
    db.execute('attach ? as tools',(tools.resolve().as_uri()+'?mode=ro',))
    key=dict(method=pin(Path(__file__).read_text()),tools=dict(db.execute('select * from provenance')),
             yosys=pin(Path(os.environ['YS']).read_bytes().hex()),
             mapping=pin(Path(__file__).with_name('cones.py').read_text()))
    write(out/'settings.json',key)
    counts=Counter()
    for h,src,scope,res,final in db.execute("""select sha,content,scope,result,selected
            from blob join (select sha,max(kind='submission' and (reward=1 or stage='intake')) selected
            from session join revision using(id) where filename glob '*.sv' or filename glob '*.v'
            group by sha) using(sha) left join evidence using(sha) order by sha"""):
        require(pin(src)==h and scope,'Incomplete screen')
        counts['rtl']+=1
        if scope!='module':
            continue
        flags={r[0] for r in json.loads(res)['vl']['issues']}
        for route in ('finite','risks'):
            if route=='risks' and not (final and flags & RISKS):
                continue
            dest=out/route/(h+'.json')
            if not dest.exists():
                record=finite(h,src) if route=='finite' else diagnose(h,src,flags)
                if not record:
                    continue
                write(dest,record)
            result=read(dest)
            require(result['sha']==h,'Changed artifact')
            counts[route+'/'+result['status']]+=1
    return dict(counts)


def produce(db,folder,out):
    """Freeze hypotheses by source identity. Do not overwrite rejected proposals."""
    n=Counter()
    for j in candidates(db,folder):
        proposal=vars(j)
        place=out/identity(proposal)
        write(place/'job.json',proposal)
        status=place/'decision.json'
        if not status.exists():
            begin=monotonic()
            try:
                gate=qualify(j)
                decision=dict(status='gate_pass',control=gate)
            except (ValueError,RuntimeError) as e:
                decision=dict(status='review',reason=str(e))
            write(status,dict(decision,job=identity(proposal),seconds=monotonic()-begin))
        rec=read(status)
        require(rec['job']==identity(proposal),'Unbound gate')
        n[j.kind+'/'+rec['status']]+=1
    return dict(n)


def main():
    cli=ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest='action',required=True)
    for name in ('ingest','analyze','produce'):
        p=sub.add_parser(name)
        p.add_argument('index',type=Path)
        p.add_argument('source',type=Path)
        if name!='ingest':
            p.add_argument('out',type=Path)
    a=cli.parse_args()
    if a.action=='ingest':
        ingest(a.index,a.source)
    else:
        with database(a.index) as db:
            print(json.dumps((analyze if a.action=='analyze' else produce)(db,a.source,a.out)))


if __name__=='__main__':
    main()
