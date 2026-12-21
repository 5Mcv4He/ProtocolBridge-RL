"""A frame assembler independent of the RTL phase counter and publication logic."""
from random import Random
from task_families.clocked_services.score import pack
from .design import SPMI

STAGES = {'public':(1021,40),'terminal':(39351,480),'heldout':(1993,350)}


def protected(i):
    a,b = (i&0x17).bit_count()%2,1-(i&0x3a).bit_count()%2
    return i+64*a+128*b


def checksum(data):
    s = sum(data)
    while s>=256:
        s = s%256+s//256
    return 255-s


def drivers(c,seed,n):
    bus = c.family==SPMI
    head = 42 if bus else protected(18)
    rng = Random(seed)

    def row(x,first=0,read=0,bad=0,rst=0,abort=0,valid=1):
        odd = 1-(x.bit_count()%2)
        return (rst,abort,read,first,x,valid)+((odd^bad,) if bus else ())

    yield row(head,1,1,rst=1)
    for t in range(n):
        x,y = (16,73) if t<2 else (241,73) if t<4 else (rng.randrange(256),rng.randrange(256))
        yield row(head if t<4 or t%4 else head^(1<<(t//4%8)),1,valid=t%2)
        yield row(x,bad=int(t==2 or t>4 and t%13==0))
        if t>=4:
            for _ in range(rng.randrange(4)):
                yield row(rng.randrange(256),read=rng.randrange(3)==0,valid=0)
        if bus:
            yield row(y,read=int(t%3==1),bad=int(t>3 and t%11==0))
        else:
            yield row(y)
            seq = [x,y] if c.mode.startswith('classic') else [head,x,y]
            yield row(checksum(seq)^int(t>4 and t%7==0),read=int(t%3==1))
        if t>=4:
            yield row(head,1)
            yield row(78)
            yield row(192,abort=int(t%5==1),rst=int(t%9==2))
            yield row(head,1,abort=int(t%3==0))
            for _ in range(rng.randrange(7)):
                yield row(rng.randrange(256),read=rng.randrange(2),valid=rng.randrange(2))
    yield row(0,valid=0)


def predict(c,seq):
    bus = c.family==SPMI
    slot = frame = None
    for rst,abort,take,start,octet,valid,*parity in seq:
        if rst:
            slot = frame = None
            yield (0,)*6
            continue
        busy,old = frame is not None,slot
        if take:
            slot = None
        fault = drop = put = False
        if abort:
            frame = None
        elif start:
            frame = [] if octet==(42 if bus else protected(18)) else None
        elif busy and valid:
            frame.append((octet,*parity))
            if len(frame)==(2 if bus else 3):
                x,y = frame[0][0],frame[1][0]
                if bus:
                    fault = any((b.bit_count()+p)%2==0 for b,p in frame)
                else:
                    fields = [x,y] if c.mode.startswith('classic') else [protected(18),x,y]
                    fault = frame[-1][0]!=checksum(fields)
                frame = None
                if not fault:
                    drop = (old if c.mode.endswith('defer') else slot) is not None
                    put = not drop
                    if put:
                        slot = x*256+y if c.mode.startswith('swap') else y*256+x
        yield tuple(map(int,(busy,put,fault,drop,old is not None,old or 0)))


def material(c,role):
    seed,n = STAGES[role]
    seq = [tuple(map(int,row)) for row in drivers(c,seed,n)]
    return pack(c,seq,predict(c,seq),seed)
