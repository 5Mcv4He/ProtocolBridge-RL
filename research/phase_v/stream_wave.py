"""Six starts for every ownership rule and role, plus fixed diagnostic probes."""
from research.phase_iv6.coverage import require
from . import stream_entry, semantics


def index():
    return {item['config']:(bank,item,slot,p)
            for bank in (stream_entry.STREAMS,stream_entry.PROBES)
            for item,slot,p in bank.catalog()}


def schedule(entries):
    require(len(entries)==76,'Stream panel changed')
    for wave in range(1,4):
        for n,k in enumerate(sorted(entries,key=lambda k:semantics.key('ownership',wave,k))):
            bank,i,s,p = entries[k]
            yield dict(wave=wave,trial=f'flow-v1-w{wave}-{n:02d}',stem=bank.stem,
                       config=k,slot=s,family=i['family'],role=i['activity'],arm=s['origin'],
                       rule=p.mode if bank.stem=='stream' else p.distance)


def blocks(entries):
    jobs = list(schedule(entries))
    offsets = [0,*range(2,len(jobs),10)]
    for i,j in zip(offsets,offsets[1:]+[len(jobs)],strict=True):
        yield 'history-'+jobs[i]['trial'],jobs[i:j]
