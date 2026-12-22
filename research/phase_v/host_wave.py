"""Host assertions on decoded events. The task interface is restricted to a property body."""
from dataclasses import asdict
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import digest,read,require
from . import host_properties as host, property_suite as base, semantics

EVIDENCE = Path('experiments/phase-v/host-vcs.jsonl')
PIN = '03483646773cdee5fa045ff2b87aa7e358d3d28282887afea23c96c3907dbb89'
engine = host.engine
v = base.v


class Host(base.Properties):
    stem = 'host'
    def receipts(self):
        return [EVIDENCE,Path(host.__file__),Path(host.property_gate.__file__)]

    def audit(self,prefix=None,replay=False):
        require(digest(EVIDENCE)==PIN,'Unqualified SVA bank')
        for (info,_,_),result in zip(host.examples(),read(EVIDENCE),strict=True):
            require(info.items()<=result.items() and all(
                result[k+'_exit']==0 and result[k+'_seconds']>0 and len(result[k+'_sha256'])==64
                for k in ('compile','run')),'Changed controls')
            host.verify(info,result)

    def catalog(self):
        self.audit()
        for p in host.objects():
            for k in ('direct','rewrite'):
                meta = dict(task=p.name,kind=p.family,origin=k,spec=fingerprint(p.spec()),
                            initial=fingerprint(p.source(k)),verifier=v.api.digest(engine.Grade.identity()))
                slot = dict(meta,condition=v.api.digest(meta),bank=PIN,feedback='category',
                            arm=k,limits=asdict(v.Limits(3,False,actions=16,requests=16)))
                item = dict(file='property.sv',config=base.configuration(slot,'property.sv'),
                            family=p.family,activity='assertion',key=slot['condition'],runtime='direct')
                yield item,slot,p


BANK = Host()


def index():
    return {item['config']:(BANK,item,s,p) for item,s,p in BANK.catalog()}


def schedule(entries):
    require(len(entries)==12,'Incomplete host assertion panel')
    for wave in range(1,4):
        for n,k in enumerate(sorted(entries,key=lambda k:semantics.key('host-v1',wave,k))):
            bank,item,s,p = entries[k]
            yield dict(wave=wave,trial=f'host-v1-w{wave}-{n:02d}',stem=bank.stem,
                       config=k,slot=s,family=p.family,role=item['activity'],arm=s['origin'],
                       rule=p.event,parent=None)


def blocks(entries):
    jobs = list(schedule(entries))
    offsets = [0,2,12,22,32,36]
    for i,j in zip(offsets[:-1],offsets[1:],strict=True):
        yield 'history-'+jobs[i]['trial'],jobs[i:j]


def witness(entries,slot,text):
    p = entries[slot['trial']][3]
    rule = engine.parse(p,text.encode())
    require(not any(engine.compare(p,rule,'public')[k] for k in ('hit','same','following')),
            'Expected a public pass')
    for a,b in host.product(p.vectors(),repeat=2):
        if engine.oracle(p,a,b)!=engine.effect(p,rule,a,b):
            return dict(trial=slot['trial'],source=fingerprint(text),previous=a,current=b)
    raise ValueError('No missing check')
