"""Independent transaction oracle and testbench packing for synchronous channels."""
from collections import deque
from pathlib import Path
from random import Random

from research.phase_ii.audit import require
from .design import FIFO

STAGES = {'public':(43,96),'terminal':(709,1200),'heldout':(4099,904)}


def drivers(c,seed,n):
    rng = Random(seed)
    fifo = c.family==FIFO
    # Reset deterministically. Fill, exchange at full beyond wrap, drain, then
    # check cancellation with storage occupied and a simultaneous new offer.
    yield (1,0,0,0,0) if fifo else (1,0,0,0,0,0,0,0)
    for i in range(20):
        if fifo:
            yield (int(i==18),int(i==14),int(i<9 or i>=13),int(3<=i<=12 or i>=16),17+i)
        else:
            yield (int(i==15),3 if i<10 or i>=14 else 0,i%16,15-i%16,1,
                   int(i>=3),128+i,0 if i in (3,4,15) else 3)
    for i in range(n):
        rst = int(rng.randrange(41)==0)
        if fifo:
            yield rst,int(rng.randrange(29)==0),rng.randrange(2),rng.randrange(2),rng.randrange(256)
        else:
            yield (rst,rng.randrange(4),rng.randrange(16),rng.randrange(16),
                   rng.randrange(2),rng.randrange(2),rng.randrange(256),rng.randrange(4))


def predict(c,seq):
    q = deque()
    preferred = 0
    for row in seq:
        level = len(q)
        if row[0] or (c.family==FIFO and row[1]):
            q.clear()
            preferred = 0
            yield (0,)*len(c.outputs)
        elif c.family==FIFO:
            _,_,push,pop,data = row
            early = pop and not q and c.mode=='stored'
            byte = q.popleft() if pop and q else None
            put = push and len(q)<3
            if put:
                q.append(data)
            if pop and byte is None and not early and q:
                byte = q.popleft()
            yield int(put),int(byte is not None),byte or 0,level
        else:
            _,offers,t0,t1,grant,reply,data,take = row
            valid = tag = payload = issued = retire = 0
            if reply and q:
                owner,tag = q[0]
                valid = 1<<owner
                payload = data
                if take & valid:
                    q.popleft()
                    retire = 1
            if grant and offers and len(q)<3:
                owner = next(i for i in [preferred,1-preferred] if offers & (1<<i))
                issued = 1<<owner
                q.append((owner,(t0,t1)[owner]))
                if c.mode=='rotate':
                    preferred = 1-owner
            yield issued,valid,tag,payload,retire,level
        require(len(q)<=3,'Broken capacity invariant')


def bits(fields,values):
    result = ''
    for (n,_),x in zip(fields,values,strict=True):
        require(type(x) is int and 0<=x<2**n,'Invalid vector field')
        result += f'{x:0{n}b}'
    return result


def slices(bus,fields):
    hi = sum(w for w,_ in fields)
    for w,_ in fields:
        yield f'{bus}[{hi-1}:{hi-w}]'
        hi -= w


def material(c,role):
    seed,n = STAGES[role]
    seq = list(drivers(c,seed,n))
    packets = [(bits(c.inputs,x),bits(c.outputs,y)) for x,y in zip(seq,predict(c,seq),strict=True)]
    width = len(packets[0][1])
    if c.observer:
        rng = Random(117*seed)
        masks = [1<<i for i in range(width)]
        masks.extend(rng.randrange(1<<width) if rng.randrange(3) else 0 for _ in range(len(seq)-width))
        rng.shuffle(masks)
        # Both copies begin with reset. The same inputs support clean and corrupt observations.
        rows = [x+y+'0' for x,y in packets]
        rows.extend(x+format(int(y,2)^mask,f'0{width}b')+str(int(bool(mask)))
                    for (x,y),mask in zip(packets,masks,strict=True))
    else:
        rows = [x+y for x,y in packets]
    drive = c.inputs+(c.outputs if c.observer else [])
    answer = [(1,'bad')] if c.observer else c.outputs
    wires = [*slices('stimulus',drive),*slices('actual',answer)]
    tb = Path(__file__).with_name('monitor.sv').read_text()
    for key,value in dict(ROW_WIDTH=len(rows[0]),DRIVE_WIDTH=sum(w for w,_ in drive),
                          ANSWER_WIDTH=sum(w for w,_ in answer),TOTAL=len(rows),
                          CONNECT=', '.join(wires)).items():
        tb = tb.replace(key,str(value))
    return tb,'\n'.join(rows)+'\n',len(rows)
