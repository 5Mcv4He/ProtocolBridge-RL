"""Can a solver minimize a verified, separating but overlong production test?"""
from dataclasses import dataclass
from pathlib import Path
import sys
from types import SimpleNamespace

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import digest, read, require
from task_families.production_test.verify import Grade
from . import production_entry, production_review as review, semantics
from .text_bank import TextBank

DATA = production_entry.DATA/'study'
PIN = 'c8114ad8c84041e7d6ffabd7c68e99047eb03d288fc457ecb8d6fe5342eb6a41'


@dataclass(frozen=True)
class Repair:
    base: review.design.Contract
    ancestor: dict
    reveal: bool

    @property
    def model(self):
        return self.base.model

    @property
    def family(self):
        return self.base.family

    @property
    def pairs(self):
        return self.base.pairs

    @property
    def limit(self):
        return self.base.limit

    @property
    def name(self):
        return self.base.name+'_shorten_v1'

    def spec(self):
        extra = f' The shortest length is {self.limit}.' if self.reveal else ''
        return self.base.spec()+('\nThe supplied test separates all required pairs but is too long. '
            'You may replace any part of it, including the instruction order.'+extra+'\n')

    def source(self,k):
        require(k=='long','Unknown initial condition')
        return self.ancestor['submission']


def select(docs,entries):
    """Take the first verified overrun for each objective, regardless of deletion feasibility."""
    seen = set()
    for j,d in docs:
        if j['stem']!='program' or d['audit']['reward']!=0:
            continue
        job = entries[j['config']][3]
        text = d['submission']
        r = review.inspect(job,text)
        facts = r['coverage']
        if job.name in seen or facts['within_budget'] or facts['required']!=facts['separated']:
            continue
        seen.add(job.name)
        require(fingerprint(text)==d['audit']['source'],'Misbound failing program')
        yield dict(trial=j['trial'],task=job.name,submission=text,source=d['audit']['source'],
                   config=j['config'],length=r['length'],minimum=r['minimum'])


def objects():
    jobs = {p.name:p for p in review.design.objects()}
    path = DATA/'overruns.jsonl'
    require(digest(path)==PIN,'Changed parent')
    for doc in read(path):
        p = jobs[doc['task']]
        require(fingerprint(doc['submission'])==doc['source'] and doc['length']>p.limit==doc['minimum'],
                'Wrong starter')
        for reveal in (False,True):
            yield Repair(p,doc,reveal)


design = SimpleNamespace(objects=objects,STARTS=('long',))


class Bank(TextBank):
    def receipts(self):
        return [*production_entry.PROGRAM.receipts(),DATA/'overruns.jsonl']

    def audit(self,prefix=None,replay=False):
        production_entry.PROGRAM.audit(prefix,replay)
        require(digest(DATA/'overruns.jsonl')==PIN,'Unknown input')

    def catalog(self):
        for item,s,p in super().catalog():
            yield dict(item,parent_trial=p.ancestor['trial'],parent_task=p.base.name,
                       reveal=p.reveal,partition='development'),s,p


def index():
    bank = Bank(sys.modules[__name__],'minimize',PIN,production_entry.PROGRAM.industrial,
                'stimulus.json','minimization')
    return {i['config']:(bank,i,s,p) for i,s,p in bank.catalog()}


def schedule(entries):
    groups = {}
    for bank,item,slot,p in entries.values():
        groups.setdefault(p.base.name,[]).append((item,slot,p))
    for wave in range(1,4):
        for n,k in enumerate(sorted(groups,key=lambda k:semantics.key('overrun',wave,k))):
            bundle = sorted(groups[k],key=lambda x:x[2].reveal,reverse=bool((n+wave)%2))
            require(len(bundle)==2 and {p.reveal for _,_,p in bundle}=={True,False}
                    and len({s['initial'] for _,s,_ in bundle})==1 and
                    len({s['spec'] for _,s,_ in bundle})==2,'Unpaired budget hint')
            for i,(item,s,p) in enumerate(bundle):
                yield dict(wave=wave,trial=f'compact-v1-w{wave}-{n*2+i:02d}',stem='minimize',
                           pair=k,panel='compact',parent=item['parent_trial'],config=item['config'],
                           family=p.family,role=item['activity'],slot=s,arm='given' if p.reveal else 'infer')


def blocks(entries):
    jobs = list(schedule(entries))
    offsets = [0,*range(2,len(jobs),10)]
    for a,b in zip(offsets,offsets[1:]+[len(jobs)],strict=True):
        yield 'history-'+jobs[a]['trial'],jobs[a:b]
