"""Derive optimization and discrimination problems from observed complete truth tables."""
from collections import defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sqlite3

from task_families.scan_shadow.verify import BLOCK
from .cones import interface, mapped, exhaustive, prove, strip_comments
from .assets import pin,require


def policy(src):
    if not src.isascii() or len(src)>12000 or not interface(src):
        return False
    code=re.sub(r"\$(signed|unsigned)\b",r"\1",strip_comments(src))
    if re.search(r"[^a-zA-Z0-9_ \t\r\n()\[\]{}:;,+\-*/%&|^!~?=<>']|::|\(\*|\*\*|\b\d{6,}\s*:",code):
        return False
    return not BLOCK.intersection(re.findall(r'[A-Za-z_]\w*',code.split(';',1)[1].rsplit('endmodule',1)[0]))


def evaluate(src):
    if not policy(src):
        return dict(status='unsupported')
    sig=interface(src)
    sim=exhaustive(src,sig)
    if sim['status']!='resolved':
        return dict(status=sim['status'])
    graph=mapped(src,sig)
    return {k:v for k,v in {**sim,**graph}.items() if k in ('status','cells','depth','words','behavior')}


def identity(obj):
    return pin(json.dumps(obj,sort_keys=True,separators=(',',':')))


@dataclass
class Job:
    kind: str
    ref: str
    second: str
    limits: dict
    parents: list

    @property
    def name(self):
        return 'reuse_'+identity([self.kind,pin(self.ref),self.limits,
                  pin(self.second) if self.kind=='witness' else None])[:20]

    @property
    def file(self):
        return 'vector.json' if self.kind=='witness' else 'target.sv'

    def initial(self):
        return '' if self.kind=='witness' else self.ref

    def spec(self):
        if self.kind=='witness':
            return f"""Supply one unsigned decimal JSON integer input vector in vector.json which makes A and B
differ at the output. Concatenate input ports in declaration order, first at MSB.
No text or prefixes. One or more solutions exist. Use ordinary binary inputs.
A
{self.ref}
B
{self.second}
"""
        constraints=' and '.join(f'{k} <= {n}' for k,n in self.limits.items())
        return f"""Rewrite target.sv, preserving every binary input/output response of the initial
module, including boundary cases. Keep its module name and exact ports. Achieve {constraints}.
Measure with Yosys synth -noabc on the isolated module. Cells count all Boolean primitives.
Depth counts longest input-to-output gate chain (unit cost, constant/wire depth zero).
Only one flat combinational module. No state, arrays of memories, attributes, initial
blocks, system calls (except $signed and $unsigned), preprocessing, loops, hierarchy, functions, generates, delays,
gated events or undefined results. Use assign or always_comb. ASCII up to 12000 bytes.
Tests report a category. Passing requires equivalent functionality and all bounds."""

    def grade(self,src):
        if self.kind=='witness':
            if not re.fullmatch(r'(0|[1-9][0-9]{0,4})\s*',src) or int(src)>=2**interface(self.ref)[2]:
                return None,'invalid_submission',{}
            a,b=[exhaustive(t,interface(t)) for t in (self.ref,self.second)]
            require(a['status']==b['status']=='resolved','Unresolved frozen input')
            x=int(src)
            hit=a['words'].splitlines()[x]!=b['words'].splitlines()[x]
            return int(hit),'pass' if hit else 'insufficient_detection',dict(detected=hit)
        if not policy(src) or interface(src)!=interface(self.ref):
            return None,'invalid_submission',{}
        stats=evaluate(src)
        status=stats.pop('status')
        if status!='mapped':
            if status in ('unknown','timeout','simulation'):
                raise ValueError('Inconclusive engine')
            return 0,'compile_error' if status=='compile' else 'synthesis_error',dict(status=status)
        expected=exhaustive(self.ref,interface(self.ref))
        require(expected['status']=='resolved','Lost reference')
        stats['errors']=sum(a!=b for a,b in zip(expected['words'].splitlines(),
                             stats.pop('words').splitlines(),strict=True))
        proof=prove(self.ref,src)['status']
        require(proof==('distinct' if stats['errors'] else 'equivalent'),'Uncertain equivalence')
        stats['proof']=proof
        if stats['errors']:
            return 0,'not_equivalent',stats
        met=all(stats[k]<=v for k,v in self.limits.items())
        return int(met),'pass' if met else 'missing_activity',stats


def candidates(db,folder):
    """Match real versions only within a task and exact interface, never by filenames."""
    data={}
    for f in sorted(folder.glob('*.json')):
        a=json.loads(f.read_bytes())
        if a['status']=='mapped':
            data[a['sha']]=a
    groups=defaultdict(dict)
    for h,task,trial,stage,kind,step,reward,doc,src in db.execute("""
            select sha,task,trial,stage,kind,step,reward,doc,content from session
            join revision using(id) join blob using(sha) where filename glob '*.sv'
            order by kind='submission' and reward=1 desc,kind='submission' desc,id,step"""):
        if h not in data or kind=='initial' or not policy(src):
            continue
        require(pin(src)==h,'Changed RTL')
        info=dict(trial=trial,stage=stage,task=task,version=kind,step=step,sha=h,doc=doc)
        groups[task,interface(src)].setdefault(h,(src,info,data[h],kind=='submission' and reward==1))
    emitted=set()
    for versions in groups.values():
        for src,parent,a,ok in versions.values():
            if not ok:
                continue
            for target in ('cells','depth','both','witness'):
                dims=('cells','depth') if target=='both' else (target,)
                choices=[]
                for other,link,b,_ in versions.values():
                    if target=='witness':
                        if a['behavior']==b['behavior']:
                            continue
                        diff=sum(i!=j for i,j in zip(a['words'].splitlines(),b['words'].splitlines(),strict=True))
                        if not 0<diff<len(a['words'].splitlines()):
                            continue
                        rank=(diff,)
                    elif a['behavior']==b['behavior'] and all(b[k]<a[k] for k in dims):
                        rank=tuple(b[k] for k in dims)
                    else:
                        continue
                    choices.append((rank,link['sha'],other,link,b))
                if choices:
                    rank,_,other,link,b=min(choices)
                    limits={} if target=='witness' else {k:(a[k]+b[k])//2 for k in dims}
                    job=Job(target,src,other,limits,[parent,link])
                    dedup=(parent['task'],a['behavior'],target)
                    if dedup not in emitted:
                        emitted.add(dedup)
                        yield job


def qualify(job):
    """Recompute all decisions independently from the discovery cache."""
    require(interface(job.ref)==interface(job.second),'Changed ports')
    a,b=[evaluate(t) for t in (job.ref,job.second)]
    require(a['status']==b['status']=='mapped','Control mapping failed')
    if job.kind=='witness':
        differences=[int(i!=j) for i,j in zip(a['words'].splitlines(),b['words'].splitlines(),strict=True)]
        require(prove(job.ref,job.second)['status']=='distinct','No SAT counterexample')
        negative,positive=[str(differences.index(i)) for i in (0,1)]
    else:
        negative,positive=job.ref,job.second
    results=[job.grade(x) for x in (negative,positive)]
    require([x[0] for x in results]==[0,1] and results[0][1] in
            ('insufficient_detection','missing_activity'),'Unrelated rejection')
    return dict(name=job.name,kind=job.kind,parents=job.parents,spec=pin(job.spec()),
                start=pin(job.initial()),negative=pin(negative),positive=pin(positive),
                results=results,limits=job.limits)
