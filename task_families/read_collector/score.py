"""Collect target-drive intervals, retaining arbitrary gaps and Park collisions."""
from functools import lru_cache
from random import Random
from task_families.clocked_services import score as packing
from research.phase_v.edge_audit import separate

STAGES = {'public':(37,11),'terminal':(229,300),'heldout':(3307,173)}


def drivers(stage):
    seed,n = STAGES[stage]
    rng = Random(seed)
    # Bad parity on an otherwise clean zero read, then a WAIT.
    yield (1,0,0,0)
    for j in range(39):
        yield (0,1,int(2<=j<=37),int(j in (2,37)))
    for j in range(39):
        yield (0,1,int(2<=j<=37),int(j==3))
    for i in range(n):
        yield (1,1,1,1)
        status = i%8 if i%2==0 else 1
        for frame in range(2):
            bits = [rng.randrange(2) for _ in range(32)]
            ack = status if frame==0 else rng.randrange(8)
            line = [1,0]+[(ack>>j)&1 for j in range(3)]+bits+[sum(bits)%2,0]
            stop = 38 if ack==1 or rng.randrange(2) else 5
            fault = rng.randrange(1,stop+1) if i%3 else -1
            for j in range(stop+1):
                yield (int(i%13==0 and j==11),int(j==0 or rng.randrange(6)==0),
                       int(2<=j<stop)^int(j==fault),line[j])


def predict(c,seq):
    trace = None
    for reset,park,owned,x in seq:
        output = (0,0,0,0)
        if reset:
            trace = None
        elif trace is None:
            if park:
                trace = []
        else:
            trace.append((owned,x))
            if len(trace)>=5:
                ack = tuple(b for _,b in trace[1:4])
                ok,wait = ack==(1,0,0),ack==(0,1,0)
                if len(trace)==38 or (not ok and c.mode=='short'):
                    pins = [d for d,_ in trace]
                    data = [b for _,b in trace[4:-1]]
                    failed = (pins!=[0]+[1]*(len(trace)-2)+[0] or not (ok or wait)
                              or (ok and sum(data)%2!=0))
                    word = sum(b<<i for i,b in enumerate(data[:32])) if ok and not failed else 0
                    output = (1,int(wait and not failed),int(failed),word)
                    trace = None
        yield output


@lru_cache(maxsize=12)
def material(p,stage):
    seq = list(drivers(stage))
    return separate(packing.pack(p,seq,predict(p,seq),STAGES[stage][0]))
