"""Event-level predictors, independent of the register-transfer implementations."""
from pathlib import Path
from random import Random
from .design import UART
from task_families.transaction_paths import score as pins
from task_families.transaction_paths.score import bits,slices

STAGES = {'public':(103,112),'terminal':(7919,1777),'heldout':(4187,1413)}


def drivers(c,seed,n):
    rng = Random(seed)
    if c.family==UART:
        yield (1,0,1,11,1)
        yield (0,0,1,0x35,1)
        yield (0,0,1,0x92,1)
        for i in range(34):
            yield (0,int(i==19),int(i%4==1),73+i,int(i not in (0,2,5)))
    else:
        yield (1,1,0,1,3,0,0,0)
        for addr in (2,0,3,1,0,2):
            for wr in (1,0):
                yield (0,1,0,0,addr,wr,0x57de,1+addr%3)
                yield (0,1,1,0,addr^2,1-wr,0,3)
                yield (0,1,1,1,addr^1,1-wr,0,0)
    for i in range(n):
        row = [int(rng.randrange(47)==0)]
        for width,name in c.inputs[1:]:
            if name=='abort':
                row.append(int(rng.randrange(53)==0))
            elif name=='select':
                row.append(int(rng.randrange(6)>0))
            else:
                row.append(rng.getrandbits(width))
        yield tuple(row)


def predict(c,seq):
    pending = delayed = None
    frame = []
    reg = [0,0]
    for data in seq:
        if c.family==UART:
            rst,abort,put,value,tick = data
            if rst or abort:
                pending,frame = None,[]
                yield 0,0,0,0,1
                continue
            launch = pending is not None and not frame
            accept = put and (pending is None or launch)
            yield int(accept),int(launch),int(pending is not None),int(bool(frame)),frame[0] if frame else 1
            if frame and tick:
                frame.pop(0)
            if launch:
                frame = [0]+list(map(int,format(pending,'08b')[::-1]))
                if c.mode=='eight_e_one':
                    frame.append(sum(frame)%2)
                frame.append(1)
                pending = None
            if accept:
                pending = value
        else:
            rst,sel,en,allow,addr,wr,word,lanes = data
            if rst:
                pending = delayed = None
                reg = [0,0]
                yield (0,)*5
                continue
            old = tuple(reg)
            if delayed is not None:
                index,value = delayed
                reg[index] = value
                delayed = None
            ready = err = rd = 0
            if not sel:
                pending = None
            elif pending is None:
                if not en:
                    pending = addr,wr,word,lanes
            elif en and allow:
                a,w,d,s = pending
                pending = None
                ready = 1
                if a not in (0,2):
                    err = 1
                elif w:
                    index = a//2
                    value = sum((d if s>>j&1 else reg[index]) & (255<<(8*j)) for j in (0,1))
                    if c.mode=='posted':
                        delayed = index,value
                    else:
                        reg[index] = value
                else:
                    rd = reg[a//2]
            yield ready,err,rd,*old


def pack(c,seq,expected,seed):
    packets = [(bits(c.inputs,x),bits(c.outputs,y)) for x,y in zip(seq,expected,strict=True)]
    width = len(packets[0][1])
    if c.observer:
        rng = Random(117*seed)
        # Follow each flipped bit with a clean sample. Repeat from reset to
        # distinguish sticky alarms and state updates from contaminated pins.
        masks = [m for i in range(width) for m in (1<<i,0)]
        masks.extend(rng.randrange(1<<width) if rng.randrange(3) else 0 for _ in range(len(seq)-len(masks)))
        rows = [x+y+'0' for x,y in packets]
        rows.extend(x+format(int(y,2)^mask,f'0{width}b')+str(int(bool(mask)))
                    for (x,y),mask in zip(packets,masks,strict=True))
    else:
        rows = [x+y for x,y in packets]
    drive = c.inputs+(c.outputs if c.observer else [])
    answer = [(1,'bad')] if c.observer else c.outputs
    wires = [*slices('stimulus',drive),*slices('actual',answer)]
    tb = Path(pins.__file__).with_name('monitor.sv').read_text()
    for key,value in dict(ROW_WIDTH=len(rows[0]),DRIVE_WIDTH=sum(w for w,_ in drive),
                          ANSWER_WIDTH=sum(w for w,_ in answer),TOTAL=len(rows),
                          CONNECT=', '.join(wires)).items():
        tb = tb.replace(key,str(value))
    return tb,'\n'.join(rows)+'\n',len(rows)


def material(c,role):
    seed,n = STAGES[role]
    seq = list(drivers(c,seed,n))
    return pack(c,seq,predict(c,seq),seed)
