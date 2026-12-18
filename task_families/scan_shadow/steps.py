"""The scoreboard processes a list of bits. It never shifts an integer."""
from functools import lru_cache
from pathlib import Path
from random import Random


def schedule(role):
    rng = Random({'public':736,'terminal':863,'heldout':721}[role])
    def step(op,mode,bit=0,sel=0,m=65535,host=None):
        for phase in range(3 if mode else 1):
            last = not mode or phase==2
            data = bit^mode if phase==0 else rng.randrange(2)
            write = host if last else (rng.randrange(2),rng.randrange(65536)) if rng.randrange(4)==0 else None
            yield (0,mode,phase,op if last else rng.randrange(4),data,
                   sel if last else rng.randrange(2),m if last else rng.randrange(65536),
                   int(write is not None),*(write or (rng.randrange(2),rng.randrange(65536))))
    reset = (1,)*2+(0,3,1,1,65535,1,1,65535)
    yield reset
    # Force both banks, both collision directions, zero and nonzero shifts.
    for n in range({'public':24,'terminal':96,'heldout':116}[role]):
        sel = n%2
        val = rng.randrange(1,65535)
        yield from step(0,0,host=(sel,val))
        cap = rng.randrange(1,65535)
        yield from step(1,int(n%4==3),sel=sel,m=cap,host=(sel,val^65535) if n%5==1 else None)
        count = (16,1,0,17,7,16,33,15)[n%8]
        for i in range(count):
            if (i+n)%7==0:
                yield from step(0,rng.randrange(2),host=(1-sel,rng.randrange(65536)))
            yield from step(2,int((i+n)%4<2),bit=rng.randrange(2),
                            host=(sel,rng.randrange(65536)) if n%4==2 else None)
        if n%9==8:
            yield next(step(3,1))
            yield reset
            continue
        case = (n//2)%3
        host = None if not case else (sel^(case==2),rng.randrange(65536))
        yield from step(3,n%2,sel=1-sel,m=65535-cap,host=host)
    # Break correlations of target, lengths, mode, mask, selection and host writes.
    for _ in range(12 if role=='public' else 96):
        ops = [1]+[rng.choice([0,2,2,2]) for _ in range(rng.randrange(40))]+[3]
        for op in ops:
            part = step(op,rng.randrange(2),rng.randrange(2),rng.randrange(2),
                        rng.choice([0,65535,rng.randrange(65536)]),
                        None if rng.randrange(2) else (rng.randrange(2),rng.randrange(65536)))
            cancel = False
            for row in part:
                if rng.randrange(64)==0:
                    yield reset
                    cancel = True
                    break
                yield row
            if cancel:
                break
    yield from step(0,0)


def trace(c,role):
    def bits(n):
        return [(n>>i)&1 for i in range(16)]
    def word(b):
        return sum(2**i for i,x in enumerate(b) if x)
    target = saved = None
    for row in schedule(role):
        reset,mux,phase,op,pin,sel,m,we,h,value = row
        valid = serial = 0
        if reset:
            state = [bits(0),bits(0)]
            target = saved = None
        else:
            if not phase:
                incoming = int(pin!=mux)
            puts = {}
            if we:
                puts[h] = bits(value)
            if not mux or phase==2:
                if op==1:
                    target,saved = sel,bits(m)
                    shadow = state[sel].copy()
                if op==2:
                    valid,serial = 1,shadow.pop(0)
                    shadow.append(incoming)
                if op==3:
                    apply = saved if c.snapshot else bits(m)
                    new = state[target].copy()
                    for i,enable in enumerate(apply):
                        if enable:
                            if not c.clear:
                                new[i] = shadow[i]
                            elif shadow[i]:
                                new[i] = 0
                    if not c.host_wins or target not in puts:
                        puts[target] = new
                    target = None
            for addr,data in puts.items():
                state[addr] = data
        yield row,(valid,serial,*map(word,state))


@lru_cache(maxsize=32)
def material(c,role):
    lines = []
    widths = (1,1,2,2,1,1,16,1,1,16,1,1,16,16)
    for row,obs in trace(c,role):
        lines.append(''.join(f'{x:0{w}b}' for x,w in zip(row+obs,widths,strict=True)))
    tb = Path(__file__).with_name('scan.sv').read_text().replace('N_ROWS',str(len(lines)))
    return tb,'\n'.join(lines)+'\n',len(lines)
