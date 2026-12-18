"""Byte dictionaries and immutable snapshot queues. No RTL index arithmetic."""
from collections import deque
from functools import lru_cache
from pathlib import Path
from random import Random


def row(rst=0,flush=0,clear=0,wc=0,wa=0,wv=0,wd=0,mask=0,rc=0,ra=0,rv=0,rd=0):
    return (rst,flush,clear,wc,wa,wv,wd,mask,rc,ra,rv,rd)


def scenarios(role):
    rng = Random({'public':139,'terminal':281,'heldout':557}[role])
    for bank in (0,1):
        for lane in range(4):
            n = rng.getrandbits(32)
            bit = 1<<(lane*8+rng.randrange(8))
            # Pulse timing, address change, collision and late report.
            yield row(rst=1)
            yield row(wc=1,wa=bank)
            yield row()
            yield row(wa=1-bank,wv=1,wd=n,mask=15^(1<<lane),rc=1,ra=bank)
            yield row(rv=1,rd=n^bit)
            yield row(rc=1,ra=bank)
            yield row(rv=1,rd=n^bit,clear=1)
            yield row(flush=1,wc=1,rc=1)
            yield row(rc=1,ra=bank)
            yield row(rv=1,rd=n)
            # Same-address overwrite after snapshot and independent stalls.
            yield row(wc=1,wa=bank)
            for b in range(4):
                yield row(wv=1,wa=bank,wd=n+b & 0xffffffff)
            yield row(wc=1,wa=bank,rc=1,ra=bank)
            for b in range(4):
                yield row(wv=1,wa=bank,wd=(n+b)^bit if n<0xfffffffc else 0,mask=b)
            for b in range(4):
                yield row(rv=1,rd=(n+b)&0xffffffff)
            yield row(rv=1)
    for _ in range({'public':600,'terminal':2400,'heldout':1800}[role]):
        def pulse(n=2):
            return int(rng.randrange(n)==0)
        yield row(pulse(107),pulse(41),pulse(3),pulse(8),pulse(),pulse(),
                  rng.getrandbits(32),rng.randrange(16),pulse(8),pulse(),pulse(),rng.getrandbits(32))


def trace(p,role):
    mem = {}
    writes = deque()
    reads = deque()
    alarm = False
    for z in scenarios(role):
        rst,flush,clear,wc,wa,wv,wd,mask,rc,ra,rv,rd = z
        checked = wrong = 0
        if rst or flush:
            if rst or p.forget:
                mem.clear()
            writes.clear()
            reads.clear()
            alarm = False
        else:
            def take_snapshot():
                reads.clear()
                reads.extend(dict(mem.get((ra,i),{})) for i in range(4))
            if rc and not p.bypass:
                take_snapshot()
            if wc:
                writes = deque((wa,i) for i in range(4))
            elif wv and writes:
                target = mem.setdefault(writes.popleft(),{})
                for j,x in enumerate(wd.to_bytes(4,'little')):
                    if not mask&(1<<j):
                        target[j] = x
            if rc and p.bypass:
                take_snapshot()
            if not rc and rv and reads:
                data = rd.to_bytes(4,'little')
                for j,x in reads.popleft().items():
                    checked |= 1<<j
                    if data[j]!=x:
                        wrong |= 1<<j
            if clear:
                alarm = False
            if wrong and not (clear and p.dominant):
                alarm = True
        yield z,(int(bool(writes)),int(bool(reads)),checked,wrong,int(alarm))


@lru_cache(maxsize=24)
def material(p,role):
    fmt = (1,1,1,1,1,1,32,4,1,1,1,32,1,1,4,4,1)
    lines = [''.join(f'{s:0{n}b}' for s,n in zip(row+obs,fmt,strict=True))
             for row,obs in trace(p,role)]
    return (Path(__file__).with_name('monitor.sv').read_text().replace('N_ROWS',str(len(lines))),
            '\n'.join(lines)+'\n',len(lines))
