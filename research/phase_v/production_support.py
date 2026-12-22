"""Separate predicting a damaged chip's log from planning the next experiment."""
from collections import defaultdict
from dataclasses import dataclass
import json
import sys
from types import SimpleNamespace

from research.phase_iv6.coverage import require
from . import production_entry, production_review as review, production_wave, semantics
from .text_bank import TextBank

Grade = review.verify.Grade
Log = review.retest.Log


@dataclass(frozen=True)
class Supplied(Log):
    aid: str

    def spec(self):
        if self.aid=='table':
            _,words = review.retest.history(self.model,self.prefix)
            body = 'Simulated original bit streams, in hypothesis order: '+json.dumps(words)
        else:
            require(self.aid=='groups','Unknown diagnostic aid')
            body = 'Verified classes for this case, in the required order: '+json.dumps(self.classes)
        return super().spec()+'\nAdditional test engineering report. '+body+'\n'


def objects():
    for p in review.retest.objects():
        _,_,groups,minimum = review.obligations(p)
        require(groups==p.classes,'Unverified classes')
        if not minimum:
            continue  # Supplying the classes could solve the entire task.
        _,logs = review.walk(p.model,review.search.initial(p.model),p.prefix)
        require(tuple(logs)==review.retest.history(p.model,p.prefix)[1],'Wrong prediction table')
        for aid in ('groups','table'):
            yield Supplied(p.model,p.prefix,p.observed,p.restart,aid)


design = SimpleNamespace(objects=objects,STARTS=('blank',))


class Bank(TextBank):
    def receipts(self):
        return production_entry.RETEST.receipts()

    def audit(self,prefix=None,replay=False):
        production_entry.RETEST.audit(prefix,replay)


def index():
    base = production_entry.RETEST
    bank = Bank(sys.modules[__name__],'assisted',base.opened,base.industrial,
                'diagnosis.json','fault_diagnosis')
    return {i['config']:(bank,dict(i,aid=p.aid,partition='development'),s,p)
            for i,s,p in bank.catalog()}


def schedule(entries):
    parents = {p.name:(item,slot) for *_,item,slot,p in production_wave.index().values()
               if isinstance(p,Log)}
    groups = defaultdict(list)
    for _,item,slot,p in entries.values():
        base,ref = parents[p.name]
        require({k for k in slot if slot[k]!=ref[k]}=={'spec','condition'},
                'More than the report changed')
        groups[base['config']].append((item,slot,p))
    require(len(groups)==26,'Unexpected retest support')
    for wave in range(1,4):
        for n,key in enumerate(sorted(groups,key=lambda k:semantics.key('support',wave,k))):
            group = sorted(groups[key],key=lambda x:x[2].aid,reverse=bool((n+wave)%2))
            require(len(group)==2 and {p.aid for _,_,p in group}=={'groups','table'},
                    'Missing diagnostic aid')
            for i,(item,slot,p) in enumerate(group):
                yield dict(trial=f'aided-v1-w{wave}-{2*n+i:02d}',wave=wave,stem='assisted',
                           panel='support',role=item['activity'],family=p.family,pair=key,
                           arm=p.aid,parent=key,slot=slot,config=item['config'])


def blocks(entries):
    jobs = list(schedule(entries))
    offsets = [0,*range(2,len(jobs),10)]
    for start,end in zip(offsets,offsets[1:]+[len(jobs)],strict=True):
        yield 'history-'+jobs[start]['trial'],jobs[start:end]
