"""New host source with short and padded non-OK data phases, all starts matched."""
from research.phase_iv6.coverage import require
from research.phase_ii import challenge
from . import collector,semantics
from .channels import Bank,main


class HostBank(Bank):
    def audit(self,prefix=None,replay=False):
        super().audit(prefix,replay)
        for p in collector.design.objects():
            other = collector.design.peer(p)
            require(p.spec()!=other.spec() and all(p.source(k)==other.source(k)
                    for k in collector.design.STARTS),'Incompatible starts')
            if replay:
                for stage in collector.score.STAGES:
                    mat = collector.score.material(p,stage)
                    result = challenge.simulate(prefix,mat,p.source('opposite'))
                    collector.GATE.verify(dict(task=p.name,control='opposite',length=mat[2]),result)


BANK = HostBank(collector,'collector',
                '846d10209abbafa4c2de8aa10b20258026c3fc65eccedb1958101d9f7072b400',
                'd720fdc65eb62d97737688cde0d26ea58816142b11cc0ffffda87e4174efe422')


def index():
    return {item['config']:(BANK,item,s,p) for item,s,p in BANK.catalog()}


def schedule(entries):
    require(len(entries)==12,'Unexpected coverage')
    for wave in range(1,4):
        for n,k in enumerate(sorted(entries,key=lambda k:semantics.key('collector-v1',wave,k))):
            bank,item,s,p = entries[k]
            yield dict(wave=wave,trial=f'collector-v1-w{wave}-{n:02d}',stem=bank.stem,
                       config=k,slot=s,family=p.family,role=item['activity'],arm=s['origin'],
                       rule=p.mode,parent=None)


def blocks(entries):
    jobs = list(schedule(entries))
    offsets = [0,2,12,22,32,36]
    for i,j in zip(offsets[:-1],offsets[1:],strict=True):
        yield 'history-'+jobs[i]['trial'],jobs[i:j]


if __name__=='__main__':
    main(BANK)
