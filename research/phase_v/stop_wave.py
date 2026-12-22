"""Matched stopping-only design with and without observed read histories."""
from collections import defaultdict
import json
import sys

from research.phase_iv6.coverage import require
from task_families.production_test import stopping as design
from task_families.production_test.stopping import Grade
from . import adaptive_entry, probe_wave, semantics
from .text_bank import TextBank

verifier_sources = probe_wave.verifier_sources


class StopsBank(TextBank):
    def receipts(self):
        return adaptive_entry.BANK.receipts()

    def audit(self,prefix=None,replay=False):
        adaptive_entry.BANK.audit(prefix,replay)


def index():
    b = adaptive_entry.BANK
    bank = StopsBank(sys.modules[__name__],'stop',b.opened,b.industrial,
                     'stops.json','early_termination')
    return {i['config']:(bank,i,s,p) for i,s,p in bank.catalog()}


def control(entry):
    return json.dumps(design.independent(entry[3]))


def schedule(entries):
    groups = defaultdict(list)
    for _,item,s,p in entries.values():
        groups[p.name].append((item,s,p))
    require(len(groups)==8,'Repeated or omitted design')
    for wave in range(1,4):
        for n,key in enumerate(sorted(groups,key=lambda k:semantics.key('stops',wave,k))):
            arms = sorted(groups[key],key=lambda x:x[2].assisted,reverse=bool((n+wave)%2))
            require(len(arms)==2 and {p.assisted for _,_,p in arms}=={True,False}
                    and {k for k,v in arms[0][1].items() if v!=arms[1][1][k]}=={'condition','spec'},
                    'Only read history may change')
            for i,(item,s,p) in enumerate(arms):
                yield dict(trial=f'stops-v1-w{wave}-{2*n+i:02d}',stem='stop',wave=wave,
                           arm='reads' if p.assisted else 'rules',family=p.family,role=item['activity'],
                           slot=s,config=item['config'],pair=key,parent=None)


def blocks(entries):
    jobs = list(schedule(entries))
    for a,b in ((0,2),(2,12),(12,22),(22,32),(32,42),(42,48)):
        yield 'history-'+jobs[a]['trial'],jobs[a:b]
