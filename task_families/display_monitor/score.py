"""Score by source sample number, never by DUT shift-register structure."""
from pathlib import Path
from random import Random
from functools import lru_cache

from . import design
from research.phase_ii.audit import require


def inputs(c,role):
    r = Random({'public':214,'terminal':269,'heldout':913}[role])
    def source():
        return (r.randrange(2),r.randrange(2),r.randrange(2),r.randrange(2),r.getrandbits(24))
    def noisy(reset,ce):
        return (reset,ce,*source(),r.randrange(2),*source()[1:])
    yield noisy(1,1)
    # Include an error-free delayed stream, full line geometry, then interactions.
    for fault in ('none','width','control','blank','repeat','stall','random'):
        values = []
        yield noisy(1,0)
        count = {'public':2,'terminal':5,'heldout':6}[role]
        for n in range(count*196+c.depth):
            line,pos = divmod(n,196)
            f = int((line%2==0) != (pos not in (0,1)))
            values.append((f,int(line!=1),int(pos>=2),int(10<=pos<186),r.getrandbits(24)))
            if fault=='stall' and n%23==3:
                yield noisy(0,0)
                yield noisy(0,0)
            if n<c.depth:
                yield (0,1,*values[n],1,*source()[1:])
                continue
            _,v,h,e,x = values[n-c.depth]
            q = (n-c.depth)%196
            known = 1
            if fault=='width':
                x ^= 1<<(23 if q%2 else 16)
            elif fault=='control':
                known = int(q not in (0,10,15))
                v ^= int(q==3)
                h ^= int(q==22)
                e ^= int(q==15)
            elif fault=='blank' and not e:
                x ^= 255
            elif fault=='repeat':
                if q in (0,11,13):
                    known = 0
                if q in (10,12,13):
                    x ^= 1
                e ^= int(q in (16,17))
            elif fault=='random':
                x ^= r.getrandbits(24)
                v,h,e,known = [r.randrange(2) for _ in range(4)]
            yield (0,1,*values[n],known,v,h,e,x)
    for i in range({'public':512,'terminal':2540,'heldout':3059}[role]):
        yield noisy(int(r.randrange(30)==0),int(r.randrange(5)!=0))


def trace(c,role):
    history = []
    seen = set()
    for row in inputs(c,role):
        reset,ce,wide,v,h,e,x,known,vs,hs,en,y = row
        flags = alert = 0
        if reset:
            history.clear()
            seen.clear()
        elif ce:
            if not history or (history[-1][1] and not h):
                line = len(history)
                width = 24 if wide or not c.adaptive else 16
            history.append((v,h,e,x,line,width))
            if len(history)>c.depth:
                u,t,de,pixel,tag,bits = history[-1-c.depth]
                alarms = [de and en and pixel%2**bits!=y%2**bits,
                          de!=en,not known or t!=hs or u!=vs]
                for i,enabled in enumerate(alarms):
                    if enabled:
                        flags += 2**i
                        identity = tag,i if c.per_kind else 0
                        if identity not in seen:
                            alert = 1
                        seen.add(identity)
        yield row,(flags,alert)


@lru_cache(maxsize=30)
def material(c,role):
    fmt = (1,1,1,1,1,1,24,1,1,1,1,24,3,1)
    lines = [''.join(f'{s:0{n}b}' for s,n in zip(row+obs,fmt,strict=True))
             for row,obs in trace(c,role)]
    return (Path(__file__).with_name('monitor.sv').read_text().replace('N_ROWS',str(len(lines))),
            '\n'.join(lines)+'\n',len(lines))
