"""Mine observable changes between real revisions without assigning correctness to either."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import re

from .assets import pin,require
from .cones import PORT
from .factory import identity
from .pipeline import database,read,write
from .screen import eligible,strip_comments,command

WORDS=tuple(w for n in (1,2,3) for w in product(range(4),repeat=n))


def ports(src):
    if eligible(src)!='module':
        return
    code=strip_comments(src)
    head=re.match(r'\s*module\s+target\s*\(([^;]*)\)\s*;',code)
    if not head or not re.search(r'\bposedge\s+clk\b',code):
        return
    if re.search(r'#|\b(?:fork|wait|repeat|for|function|task|assert|generate|assign_deassign)\b',code):
        return
    pins={}
    for tok in head[1].split(','):
        field=tok.strip()
        m=PORT.fullmatch(field)
        if m:
            kind,n,size=m[1],m[3],int(m[2] or 0)+1
        elif pins and re.fullmatch(r'[a-zA-Z_]\w*',field):
            n=field
        else:
            return
        if n in pins or size>128:
            return
        pins[n]=(kind,size)
    if pins.get('clk')!=('input',1) or pins.get('rst')!=('input',1):
        return
    inp=[(k,w) for k,(t,w) in pins.items() if t=='input' and k not in ('clk','rst')]
    out=[(k,w) for k,(t,w) in pins.items() if t=='output']
    if inp and out and sum(w for _,w in inp+out)<=192:
        return inp,out


def alphabet(signature):
    n=sum(w for _,w in signature[0])
    return list(dict.fromkeys([0,2**n-1]+[int(pin(str(i)),16)%(2**n) for i in range(16)]))[:4]


def harness(sig,order):
    ins,outs=sig
    bits=sum(w for _,w in ins)
    n=sum(w for _,w in outs)
    drive=','.join(k for k,_ in ins)
    sample=','.join(k for k,_ in outs)
    wiring=['.clk(clk)','.rst(rst)',*('.'+k+'('+k+')' for k,_ in ins+outs)]
    decl='\n'.join(f"{'reg' if (k,w) in ins else 'wire'} [{w-1}:0] {k};" for k,w in ins+outs)
    steps=[]
    levels=alphabet(sig)
    for word in order:
        steps.extend(['rst=1; pb6_data=0; #2 clk=1; #2 clk=0; #2 clk=1; #2 clk=0; rst=0;'])
        for symbol in word:
            steps.append(f"pb6_data={bits}'d{levels[symbol]}; #2 clk=1; #2 clk=0;")
        steps.append('#1 $display("P %b",{'+sample+'});')
    return f"""module pb6;
reg clk,rst;
reg [{bits-1}:0] pb6_data;
{decl}
always @* {{{drive}}}=pb6_data;
target u_pb6({','.join(wiring)});
initial begin
clk=0;
{chr(10).join(steps)}
$finish(0);
end
endmodule
""",n


def observe(src,order=WORDS):
    sig=ports(src)
    require(sig and len(alphabet(sig))==4,'Ineligible interface')
    tb,w=harness(sig,order)
    iv=Path(os.environ['IV']).resolve()
    with TemporaryDirectory() as td:
        env=dict(PATH=os.defpath,TMPDIR=td)
        (Path(td)/'tb.sv').write_text(tb)
        (Path(td)/'rtl.sv').write_text(strip_comments(src))
        rc,log,tc=command([iv/'bin/iverilog','-B',iv/'lib/ivl','-g2012','-s','pb6',
                           '-o','sim','tb.sv','rtl.sv'],env,td)
        if rc!=0:
            return dict(status='compile' if rc and rc>0 else 'unknown',log=pin(log))
        rc,data,ts=command([iv/'bin/vvp','-M',iv/'lib/ivl','sim'],env,td)
    values=re.findall(r'^P ([01zx]+)$',data,re.M)
    if rc!=0 or len(values)!=len(order) or any(len(v)!=w for v in values):
        return dict(status='incomplete')
    if any(set(v)-set('01') for v in values):
        return dict(status='indeterminate')
    return dict(status='resolved',values=values,signature=identity([sig,order,values]),
                compile_s=tc,simulation_s=ts)


def streams(db):
    return db.execute("""select family,contract,id,step,sha,content from session join revision using(id)
        join blob using(sha) where filename='target.sv' and kind='edit' and family is not null
        and instr(content,'posedge')>0 order by family,id,step""")


def select(db,limit):
    groups=defaultdict(list)
    seen=set()
    for family,contract,key,step,h,src in streams(db):
        if h in seen:
            continue
        seen.add(h)
        sig=ports(src)
        if sig and len(alphabet(sig))==4:
            groups[family].append((family,contract,key,step,h))
    picked=[]
    for offset in range(max(map(len,groups.values()),default=0)):
        for group in groups.values():
            if offset<len(group):
                picked.append(group[offset])
                if limit and len(picked)>=limit:
                    return picked
    return picked


def run(db,folder,limit):
    selected=select(db,limit)
    write(folder/'selection.json',dict(limit=limit,method=pin(Path(__file__).read_text()),rows=selected))
    counts=Counter()
    for i,(family,contract,key,step,h) in enumerate(selected):
        dest=folder/'results'/(h+'.json')
        if not dest.exists():
            src,=db.execute('select content from blob where sha=?',(h,)).fetchone()
            require(pin(src)==h,'Source mismatch')
            record=observe(src)
            write(dest,dict(sha=h,**record))
        info=read(dest)
        require(info['sha']==h,'Replaced result')
        counts[info['status']]+=1
        if (i+1)%1000==0:
            print(i+1,dict(counts),flush=True)
    print(len(selected),len(set(x[0] for x in selected)),dict(counts))


if __name__=='__main__':
    cli=ArgumentParser(description=__doc__)
    cli.add_argument('db',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--limit',type=int,default=0)
    args=cli.parse_args()
    with database(args.db) as conn:
        run(conn,args.out,args.limit)
