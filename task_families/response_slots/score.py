"""Reference transactions are retired from lists of addresses, without RTL counters."""
from random import Random
from task_families.clocked_services.score import pack
from .design import READ

STAGES = {'public':(44,128),'terminal':(291,1960),'heldout':(919,1757)}


def drivers(c,seed,n):
    if c.family==READ:
        yield from [(1,0,0,1,0,1,1),(0,1,14,1,0,0,0),(0,1,38,1,0,1,0),
                    (0,0,17,0,92,0,1),(0,0,19,1,57,1,0),(0,1,65,1,12,0,0),
                    (0,1,65,0,8,0,1),(0,0,0,0,0,0,0)]
    else:
        yield from [(1,0,0,0,0,0,0,0),(0,1,1,1,254,0,1,0),(0,1,0,1,38,0,0,0),
                    (0,1,1,0,88,1,1,0),(0,0,1,0,7,1,0,1),(0,1,1,1,99,1,1,0),
                    (0,0,0,0,0,1,0,0),(0,0,0,0,0,1,1,0)]
    rng = Random(seed)
    for i in range(n):
        yield (int(not rng.randrange(37)),*(rng.getrandbits(w) for w,name in c.inputs[1:]))


def predict(c,seq):
    bypass = c.mode.startswith('elastic')
    if c.family==READ:
        for rst,push,addr,done,data,err,take in seq:
            if rst:
                pending = []
                response = None
                age = 0
                yield (0,)*7
                continue
            valid = response is not None
            retire = valid and take
            space = len(pending)-int(bypass and retire)<2
            driving = bool(pending) and not valid
            access = driving and age>0
            yield (int(space),int(driving),int(access),pending[0] if driving else 0,
                   int(valid),*(response or (0,0)))
            if retire:
                pending.pop(0)
                response = None
            if driving:
                age += 1
                if access and done:
                    response = (0 if err and c.mode.endswith('zero') else data,err)
                    age = 0
            if push and space:
                pending.append(addr)
    else:
        for rst,req,tag,two,base,beat,rid,err in seq:
            if rst:
                jobs = {}
                yield (0,)*5
                continue
            used = sum(1<<i for i in jobs)
            ready = tag not in jobs
            orphan = beat and rid not in jobs
            final = addr = 0
            if beat and not orphan:
                addr = jobs[rid].pop(0)
                if not jobs[rid] or err and c.mode.endswith('abort'):
                    del jobs[rid]
                    final = 1
            if bypass:
                ready = tag not in jobs
            if req and ready:
                jobs[tag] = [base]+[(base+4)%256]*two
            yield (int(ready),int(orphan),final,addr,used)


def material(c,role):
    seed,n = STAGES[role]
    seq = list(drivers(c,seed,n))
    return pack(c,seq,predict(c,seq),seed)
