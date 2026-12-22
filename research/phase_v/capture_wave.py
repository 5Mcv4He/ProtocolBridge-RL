"""One initial file per interface, role and start. Crossed rule pairs are research only."""
from research.phase_iv6.coverage import require
from research.phase_ii import challenge
from . import capture,semantics
from .channels import Bank,main


class CaptureBank(Bank):
    def catalog(self):
        for i,s,p in super().catalog():
            if p.observer and p.family=='uart':
                i = dict(i,activity='checker_design')
            yield i,s,p

    def audit(self,prefix=None,replay=False):
        super().audit(prefix,replay)
        for p in capture.design.objects():
            alternate = capture.design.peer(p)
            require(p.spec()!=alternate.spec() and all(p.source(k)==alternate.source(k)
                    for k in capture.design.STARTS),'Unmatched starters')
            if replay:
                for stage in capture.score.STAGES:
                    mat = capture.score.material(p,stage)
                    result = challenge.simulate(prefix,mat,p.source('opposite'))
                    capture.GATE.verify(dict(task=p.name,control='opposite',length=mat[2]),result)


BANK = CaptureBank(capture,'capture',
                   '25b01528ba6b680ee150c0cf698ac28a81f56d792d8c47b0b73627459ad77262',
                   '08efeb2c00b4ea2a18e377e752edc6334db24e4160cfda5ca70839c85f950472')


def index():
    return {item['config']:(BANK,item,s,p) for item,s,p in BANK.catalog()}


def schedule(entries):
    require(len(entries)==24,'Unexpected coverage')
    for wave in range(1,4):
        ordered = sorted(entries,key=lambda k:semantics.key('capture-v1',wave,k))
        for n,k in enumerate(ordered):
            bank,item,s,p = entries[k]
            yield dict(wave=wave,trial=f'capture-v1-w{wave}-{n:02d}',stem=bank.stem,
                       config=k,slot=s,family=p.family,role=item['activity'],arm=s['origin'],
                       rule=p.mode,parent=None)


def blocks(entries):
    jobs = list(schedule(entries))
    offsets = [0,*range(2,len(jobs),10)]
    for i,j in zip(offsets,offsets[1:]+[len(jobs)],strict=True):
        yield 'history-'+jobs[i]['trial'],jobs[i:j]


if __name__=='__main__':
    main(BANK)
