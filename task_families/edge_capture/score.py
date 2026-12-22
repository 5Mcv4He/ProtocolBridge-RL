"""An independent frame parser and a list-based admission oracle."""
from functools import lru_cache
from random import Random

from task_families.clocked_services import score as packing
from .design import require

STAGES = {'public':(113,6),'terminal':(991,256),'heldout':(7919,84)}


def drivers(c,stage):
    seed,n = STAGES[stage]
    rng = Random(seed)
    if c.family=='queue':
        yield (1,3,2,1,1)
        # One stored, then two offers with room, then two with just one slot.
        yield from [(0,1,1,0,1),(0,3,2,3,0),(0,3,3,2,1)]
        for i in range(20):
            yield (0,1,i%4,0,1)
        for i in range(n*9):
            yield (int(rng.randrange(43)==0),rng.randrange(4),rng.randrange(4),
                   rng.randrange(4),rng.randrange(2))
        return
    yield (1,0)
    # First data cell 010 (tick 2 only), second 001. All three
    # sampling policies see different bytes on this same legal input.
    yield from ((0,x) for x in [0]*4+[0,0,1,0]+[0,0,0,1]+[0]*24+[1]*4)
    for i in range(n):
        byte = i if stage=='terminal' else rng.randrange(256)
        if i%7==0:
            yield (1,1)
            yield from [(0,0),(0,1),(0,1),(0,1)]
        for j,bit in enumerate([0]+[(byte>>d)&1 for d in range(8)]+[int(i%11!=0)]):
            glitch = rng.randrange(4) if rng.randrange(4)==0 else None
            for t in range(4):
                yield (int(i%13==1 and j==i%10 and t==2),bit^int(t==glitch))
    for i in range(n*5):
        yield (int(rng.randrange(111)==0),rng.randrange(2))


def predict(c,seq):
    pending = []
    for row in seq:
        if row[0]:
            pending.clear()
            yield (0,0,0)
        elif c.family=='queue':
            _,mask,a,b,pop = row
            remove = int(pop and bool(pending))
            value = pending.pop(0) if remove else 0
            incoming = [(1<<i,x) for i,x in enumerate((a,b)) if mask>>i&1]
            if len(incoming)+len(pending)>3:
                incoming = [] if c.mode=='atomic' else incoming[:3-len(pending)]
            pending.extend(x for _,x in incoming)
            yield (sum(i for i,_ in incoming),remove,value)
        else:
            if pending or not row[1]:
                pending.append(row[1])
            def decision(offset):
                return (pending[offset+2] if c.mode=='center' else
                        int(sum(pending[offset+1:offset+4])>=2))
            if len(pending)==4 and decision(0):
                pending.clear()
            if len(pending)==40:
                ok = decision(36)
                value = sum(decision(4+4*i)<<i for i in range(8))
                pending.clear()
                yield (ok,1-ok,value*ok)
            else:
                yield (0,0,0)


@lru_cache(maxsize=24)
def material(c,stage):
    seq = list(drivers(c,stage))
    tb,rows,n = packing.pack(c,seq,predict(c,seq),STAGES[stage][0])
    # Set up inputs on a distinct time step, including the first sample.
    tb = tb.replace('reg clk;', 'reg clk = 0;').replace('  clk=0;', '')
    tb = tb.replace('    {stimulus,answer}', '    #1 {stimulus,answer}').replace('#4;', '#3;')
    require('#1 {stimulus,answer}' in tb,'Invalid sample clock')
    return tb,rows,n
