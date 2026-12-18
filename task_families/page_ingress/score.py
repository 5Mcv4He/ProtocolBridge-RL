"""Independent page oracle. Keep original bytes until the atomic commit."""
from functools import lru_cache
from pathlib import Path
from random import Random

from research.phase_iv.flash_wire import checksum,reverse


def burst(data,r,interrupt=None,ack_at=None,coincident=False):
    for i,value in enumerate(data):
        if i==interrupt:
            yield (0,1,1,0,0,r.randrange(256))
            continue
        if i in (1,80,83,253,254,255) or r.randrange(17)==0:
            yield (0,0,0,1,0,r.randrange(256))
        yield (0,int(i==0 and coincident),1,int(i==0),int(i==ack_at),value)


def stream(role):
    r = Random({'public':9007,'terminal':9037,'heldout':9143}[role])

    def page(header=False,damage=False):
        payload = bytearray(b'ONFI'+r.randbytes(250))
        if header:
            payload[r.randrange(4)] ^= 1<<r.randrange(8)
        data = payload+checksum(payload).to_bytes(2,'little')
        if damage:
            data[r.choice([4,79,80,83,253,254,255])] ^= 1<<r.randrange(8)
        return data

    yield (1,1,1,1,1,0)
    # Replace a still-pending value, then exercise same-edge retirement.
    for i in (None,None,255,80):
        yield from burst(page(),r,ack_at=i)
    for h,d in ((1,0),(0,1),(1,1)):
        yield from burst(page(h,d),r)
        yield from burst(page(),r)
    yield from burst(page(),r,interrupt=254)
    yield from burst(page(),r,coincident=True)
    yield (0,1,0,1,1,254)
    for i in range({'public':3,'terminal':16,'heldout':21}[role]):
        size = r.choice([1,3,4,81,84,253,254,255])
        yield from burst(page()[:size],r)
        if i%4==2:
            yield (1,0,1,1,0,255)
        elif i%4==3:
            yield (0,1,0,0,0,0)
        yield from burst(page(i%5==0,i%7==0),r,ack_at=r.choice([0,254,255,None]),
                         coincident=i%4==1)
    yield (0,0,0,0,1,0)
    yield (1,0,1,0,1,1)


def advance(rev,value):
    rev ^= reverse(value,8)
    for _ in range(8):
        rev = (rev>>1)^(0xa001 if rev&1 else 0)
    return rev


def trace(p,role):
    chunk = bytearray()
    mailbox = None
    for row in stream(role):
        rst,abort,valid,first,ack,value = row
        failed = complete = used = seed = 0
        if rst or ack:
            mailbox = None
        if rst or abort:
            chunk.clear()
        if valid and not rst and (not abort or p.restart):
            if first:
                chunk.clear()
                residual = reverse(0x4f4e,16)
            if first or chunk:
                if len(chunk)<254:
                    used = 1
                    seed = reverse(residual,16)
                    residual = advance(residual,value)
                chunk.append(value)
                if len(chunk)==256:
                    complete = 1
                    failed = 2*int(chunk[:4]!=b'ONFI')+int(
                        checksum(chunk[:-2])!=int.from_bytes(chunk[-2:],'little'))
                    if not failed and (mailbox is None or p.latest):
                        mailbox = int.from_bytes(chunk[80:84],'little')
                    elif failed and p.invalidate:
                        mailbox = None
                    chunk.clear()
        yield row,(used,seed,int(bool(chunk)),complete,failed,int(mailbox is not None),mailbox or 0)


@lru_cache(maxsize=24)
def material(p,role):
    fmt = (1,1,1,1,1,8,1,16,1,1,2,1,32)
    lines = [''.join(f'{s:0{n}b}' for s,n in zip(row+obs,fmt,strict=True))
             for row,obs in trace(p,role)]
    return (Path(__file__).with_name('monitor.sv').read_text().replace('N_ROWS',str(len(lines))),
            '\n'.join(lines)+'\n',len(lines))
