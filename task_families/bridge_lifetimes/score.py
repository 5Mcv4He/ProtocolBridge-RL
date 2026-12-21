"""Event-driven transaction model with separate collectors and a delayed reply."""
from random import Random
from task_families.clocked_services.score import pack
from .design import AHB

STAGES = {'public':(257,180),'terminal':(8179,2000),'heldout':(9181,1875)}


def drivers(c,seed,n):
    rng = Random(seed)
    reset = (1,)+(0,)*(len(c.inputs)-1)
    yield reset
    if c.family==AHB:
        yield 0,1,0x9b,1,17,99,3,3
        yield 0,1,0x64,0,67,10,0,1
        yield 0,0,0x14,1,55,4,3,1
        yield 0,1,0x00,1,24,20,2,1
        yield 0,1,0x00,1,24,20,1,1
    else:
        yield 0,1,0x82,0,7,4,1,3,3
        yield 0,0,0x44,1,0x56789103,1,1,3,3
        yield 0,1,0x48,0,55,1,1,3,0
        yield 0,1,0x30,0,71,3,1,1 if c.mode=='banks' else 2,3
        yield 0,0,0x00,0,17,0,0,3,1
        yield 0,0,0x00,0,17,0,0,3,0
        yield 0,0,0x00,0,17,0,1,3,0
        for a,w in ((1,0),(0,1),(1,1)):
            yield 0,a,0x04,w,12,2,0,0,0
            yield reset
            yield 0,1-a,0x86,1-w,86,8,0,3,0
            yield 0,0,0x44,0,8,1,0,3,0
            yield reset
    for i in range(n):
        yield (int(rng.randrange(37)==0),*(rng.getrandbits(w) for w,name in c.inputs[1:]))


def transfer(mode,address,data,enables,write):
    selected = 0
    if mode in ('word','byte'):
        enables = 15 if mode=='word' else 2**(address%4)
        address -= address%4
    elif mode=='swap':
        data = int.from_bytes(data.to_bytes(4,'big'),'little')
        enables = int(f'{enables:04b}'[::-1],2)
    elif mode in ('banks','stripe'):
        limit = 128 if mode=='banks' else 4
        page,offset = divmod(address,limit)
        selected = page%2
        address = page//2*limit+offset
    return (1<<selected,address,write,enables if write else 0,data if write else 0)


def predict(c,seq):
    phased = c.family==AHB
    address = data = setup = access = None
    replies = []
    zero = (0,)*6
    for row in seq:
        if row[0]:
            address = data = setup = access = None
            replies = []
            yield (0,)*len(c.outputs)
            continue
        ready,err = row[-2:]
        if setup or access:
            unit,a,w,strobe,d = setup or access
            yield (0,)*(3 if phased else 4)+(unit,int(access is not None),a,w,strobe,d)
            if setup:
                access,setup = setup,None
            elif ready & unit:
                access = None
                fail = int(bool(err & unit))
                if phased:
                    replies = [(0,1,0),(1,1,0)] if fail else [(1,0,0 if w else row[5])]
                else:
                    replies = [(0,0,1,fail)]
            continue
        if phased:
            _,req,addr,wr,wd,*_ = row
            if address is not None:
                a,w = address
                setup = transfer(c.mode,a,wd,None,w)
                address = None
                yield (0,0,0)+zero
            else:
                result = replies.pop(0) if replies else (1,0,0)
                if req and result[0]:
                    address = addr,wr
                yield result+zero
        elif replies:
            yield (replies.pop() if row[6] else replies[0])+zero
        else:
            _,av,addr,wv,wd,mask,*_ = row
            yield (int(address is None),int(data is None),0,0)+zero
            if av and address is None:
                address = addr
            if wv and data is None:
                data = wd,mask
            if address is not None and data is not None:
                setup = transfer(c.mode,address,*data,1)
                address = data = None


def material(c,role):
    seed,n = STAGES[role]
    seq = list(drivers(c,seed,n))
    return pack(c,seq,predict(c,seq),seed)
