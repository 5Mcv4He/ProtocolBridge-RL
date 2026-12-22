"""Block the two-lane queue by receiver policy, role, initial file and replicate."""
from research.phase_iv6.coverage import require
from . import capture_wave, channels, semantics


class QueueBudget(capture_wave.CaptureBank):
    panel = 'queue-budget'

    def catalog(self):
        for item,slot,p in super().catalog():
            if p.family!='queue' or slot['origin']=='design':
                continue
            require(slot['limits']['tests']==3,'Changed baseline')
            yield item,slot,p
            new = dict(slot,limits=dict(slot['limits'],tests=5))
            yield dict(item,config=channels.configuration(new,item['file'])),new,p


base = capture_wave.BANK
BANK = QueueBudget(base.engine,base.stem,base.opened,base.industrial)


def index():
    return {i['config']:(BANK,i,s,p) for i,s,p in BANK.catalog()}


def schedule(entries):
    groups = {}
    for k,(_,i,s,p) in entries.items():
        groups.setdefault(s['condition'],[]).append(k)
    require(len(entries)==16 and len(groups)==8,'Missing budget cell')
    for wave in range(1,4):
        for n,key in enumerate(sorted(groups,key=lambda h:semantics.key('budget-host-1',wave,h))):
            pair = sorted(groups[key],key=lambda k:semantics.key('budget-arm-1',wave,k))
            require(sorted(entries[k][2]['limits']['tests'] for k in pair)==[3,5],'Unmatched arms')
            for j,k in enumerate(pair):
                bank,item,s,p = entries[k]
                yield dict(wave=wave,trial=f'queue-tests-v1-w{wave}-{2*n+j:02d}',stem=bank.stem,
                           config=k,slot=s,family=p.family,role=item['activity'],arm=s['origin'],
                           rule=p.mode,parent=None)


def blocks(entries):
    jobs = list(schedule(entries))
    offsets = [0,2,12,22,32,42,48]
    for i,j in zip(offsets[:-1],offsets[1:],strict=True):
        yield 'history-'+jobs[i]['trial'],jobs[i:j]
