"""Shortest distinguishing sequences for clocked design revisions, limited alphabet."""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import re

from .assets import pin, require
from .clocked import WORDS, alphabet, observe, ports
from .factory import identity
from .pipeline import database, read, write
from .screen import command, strip_comments


def independent_tb(sig):
    """One new DUT per word. Drive pins individually, sample output ports separately."""
    inputs,outputs=sig
    levels=alphabet(sig)
    rows=['module fresh;']
    for i,word in enumerate(WORDS):
        rows.append(f'if (1) begin: case_{i}')
        for k,w in inputs:
            rows.append(f'reg [{w-1}:0] {k};')
        for k,w in outputs:
            rows.append(f'wire [{w-1}:0] {k};')
        rows.append('reg clk,rst; target dut(.*); initial begin clk=0; rst=1;')
        for step,x in enumerate([0,0,*word]):
            if step==2:
                rows.append('rst=0;')
            v=levels[x]
            for k,w in reversed(inputs):
                rows.append(f"{k}={w}'d{v%(1<<w)};")
                v>>=w
            rows.append('#3 clk=1; #3 clk=0;')
        fmt=' '.join('%b' for _ in outputs)
        names=','.join(k for k,_ in outputs)
        rows.append(f'#1 $display("F {i} {fmt}",{names}); end end')
    rows.append('initial #40 $finish; endmodule')
    return '\n'.join(rows)+'\n'


def parse(log):
    pairs=re.findall(r'^F ([0-9]+) ([01 ]+)$',log,re.M)
    table={int(i):v.replace(' ','') for i,v in pairs}
    require(len(pairs)==len(table)==len(WORDS),'Incomplete or unknown fresh traces')
    return [table[i] for i in range(len(WORDS))]


def fresh(src):
    iv=Path(os.environ['IV']).resolve()
    with TemporaryDirectory() as td:
        env=dict(PATH=os.defpath,TMPDIR=td)
        (Path(td)/'fresh.sv').write_text(independent_tb(ports(src)))
        (Path(td)/'dut.sv').write_text(strip_comments(src))
        rc,_,_=command([iv/'bin/iverilog','-B',iv/'lib/ivl','-g2012','-s','fresh',
                        '-o','sim','fresh.sv','dut.sv'],env,td,30)
        require(rc==0,'Fresh compile failed')
        rc,data,_=command([iv/'bin/vvp','-M',iv/'lib/ivl','sim'],env,td,30)
        require(rc==0,'Fresh run failed')
        return parse(data)


@dataclass
class Sequence:
    ref: str
    second: str
    parents: list
    kind: str='shortest'
    file: str='stimulus.json'

    @property
    def name(self):
        return 'seq_'+identity(['fresh-v2',self.kind,pin(self.ref),pin(self.second)])[:20]

    def initial(self):
        return ''

    def spec(self):
        sig=ports(self.ref)
        ins,outs=(', '.join(k+'('+str(w)+')' for k,w in side) for side in sig)
        return f"""Two revisions of one RTL module are shown separately below. Find a shortest
word of 1 to 3 symbols that distinguishes their final outputs. In stimulus.json
return only [word,A,B], where word is a JSON array of symbol indices (0 to 3)
and A and B are the two predicted unsigned decimal output integers.
Pack inputs {ins} and outputs {outs} in the indicated order, first at MSB.
Widths are in parentheses. The symbol table of packed input values is {alphabet(sig)}.
Start each design afresh with clk=0. Drive rst=1 and all other inputs zero
for two full clocks. Drop rst, then drive one symbol per full clock, stable
from before the rising edge through the falling edge. Sample after the last
falling edge, before changing inputs. This is a digital pin test, with no
additional traffic constraints. Any minimum-length distinction is acceptable.
A
{self.ref}
B
{self.second}
"""

    def grade(self,src):
        return self._grade(src,lambda: (fresh(self.ref),fresh(self.second)))

    def _grade(self,src,measure):
        if len(src)>256 or not re.fullmatch(r'[0-9,\[\]\s]+',src):
            return None,'invalid_submission',{}
        try:
            word,a,b=json.loads(src)
        except (ValueError,TypeError):
            return None,'invalid_submission',{}
        if (not isinstance(word,list) or tuple(word) not in WORDS or
                type(a)!=int or type(b)!=int):
            return None,'invalid_submission',{}
        x,y=measure()
        i=WORDS.index(tuple(word))
        details=dict(detect=x[i]!=y[i],predict=(int(x[i],2),int(y[i],2))==(a,b),
                     minimal=not any(p!=q and len(w)<len(word) for w,p,q in zip(WORDS,x,y)))
        for field,category in [('detect','no_difference'),('minimal','not_shortest'),
                               ('predict','prediction_mismatch')]:
            if not details[field]:
                return 0,'insufficient_detection',dict(details,reason=category)
        return 1,'pass',details


def gate(job,x,y):
    require(ports(job.ref)==ports(job.second),'Interface drift')
    tables=(fresh(job.ref),fresh(job.second))
    require(tables==(x,y),'Fresh and reset-reused DUT disagree')
    hits=[i for i in range(len(WORDS)) if x[i]!=y[i]]
    i=hits[0]
    correct=[WORDS[i],int(x[i],2),int(y[i],2)]
    wrong=[WORDS[i],correct[1],correct[1]]
    results=[job._grade(json.dumps(v),lambda: tables) for v in (wrong,correct)]
    require([s[0] for s in results]==[0,1],'Controls failed')
    return dict(name=job.name,parents=job.parents,spec=pin(job.spec()),start=pin(job.initial()),
                results=results,length=len(WORDS[i]),solutions=sum(len(WORDS[k])==len(WORDS[i]) for k in hits),
                behaviors=[identity(x),identity(y)])


def pairs(db,folder,incoming=False):
    last={}
    seen=set()
    for family,contract,key,step,h in read(folder/'selection.json')['rows']:
        row=read(folder/'results'/(h+'.json'))
        if row['status']!='resolved':
            continue
        src,=db.execute('select content from blob where sha=?',(h,)).fetchone()
        sig=ports(src)
        require(h==row['sha']==pin(src) and
                row['signature']==identity([sig,WORDS,row['values']]),'Trace mismatch')
        group=(family,contract,key,identity(sig))
        if incoming:
            origin,task,stage=db.execute('select lineage,task,stage from session where id=?',(key,)).fetchone()
            require(stage=='intake' and origin and contract,'Missing source group')
            group=(family,contract,origin,task,identity(sig))
        parent=dict(family=family,contract=contract,id=key,step=step,sha=h)
        prev=last.get(group)
        last[group]=parent,src,row
        if not prev:
            continue
        other,a,r=prev
        signature=tuple(sorted((r['signature'],row['signature'])))
        if signature[0]!=signature[1] and signature not in seen:
            seen.add(signature)
            yield Sequence(a,src,[other,parent]),r['values'],row['values']


def run(db,folder,out,incoming=False):
    write(out/'settings.json',dict(scope=identity(read(folder/'selection.json')),intake=incoming,
            engine=pin(Path(__file__).read_text()),iv=pin((Path(os.environ['IV'])/'bin/iverilog').read_bytes().hex()),
            tb=pin(Path(__file__).with_name('clocked.py').read_text())))
    counts=Counter()
    for job,x,y in pairs(db,folder,incoming):
        d=out/job.name
        write(d/'job',asdict(job))
        if not (d/'gate').exists() and not (d/'review').exists():
            try:
                result=gate(job,x,y)
            except ValueError as e:
                write(d/'review',dict(reason=str(e)))
            else:
                write(d/'gate',result)
        if (d/'gate').exists():
            counts[str(read(d/'gate')['length'])]+=1
        else:
            counts['review']+=1
        if sum(counts.values())%100==0:
            print(dict(counts),flush=True)
    print(dict(counts))


@dataclass
class Guided(Sequence):
    """Counterfactual arm. Same grading problem, search space deliberately reduced."""
    prefix: tuple=()
    kind: str='prefix'

    @property
    def name(self):
        return 'prefix_'+identity([super().name,self.prefix])[:20]

    def spec(self):
        return ('A shortest distinguishing sequence starts with '+json.dumps(list(self.prefix))+
                ' and has one additional symbol. Any shortest solution counts.\n'+super().spec())


if __name__=='__main__':
    cli=ArgumentParser(description=__doc__)
    for key in ('db','observations','out'):
        cli.add_argument(key,type=Path)
    args=cli.parse_args()
    with database(args.db) as conn:
        run(conn,args.observations,args.out)
