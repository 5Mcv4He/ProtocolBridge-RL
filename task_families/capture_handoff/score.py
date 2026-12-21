"""Schedule one absolute conversion deadline, or collect and validate a whole page."""
from functools import reduce
from operator import xor
from random import Random
from task_families.clocked_services.score import pack
from research.phase_iii.settling import Line
from .design import LINE

STAGES = {'public':(394,112),'terminal':(1841,1451),'heldout':(8742,1210)}


def drivers(c,seed,n):
    rng = Random(seed)
    if c.family==LINE:
        delay = 1 if c.mode.startswith('one') else 2
        yield (1,1,1,1,1,3,0,0,0)
        for j in range(32):
            yield 0,0,0,1,int(j<16),j%4,(j//4)%2,(j//8)%2,(27+j)%128
            for i in range(delay):
                yield 0,0,int(j%3==1 and i==delay-1),1,0,3,0,1,114
    else:
        yield 1,0,0,1,1,167
        for j in range(32):
            head = [167 if j%5!=3 else 11,j,172,86+j]
            for i,byte in enumerate(head+[reduce(xor,head)^int(j%7==4)]):
                if i==2 and j>3:
                    yield 0,0,0,0,1,255
                yield 0,int(j%9==5 and i==4),int(j%3==1 and i==4),1,int(i==0 or (j%6==2 and i==3)),byte
    for _ in range(n):
        yield (int(not rng.randrange(34)),int(not rng.randrange(15)),
               *(rng.getrandbits(w) for w,k in c.inputs[2:]))


def predict(c,seq):
    mode,policy = c.mode.split('_')
    for now,(rst,cancel,ack,*fields) in enumerate(seq):
        if rst:
            box = due = None
            page = []
            yield (0,)*6
            continue
        busy = bool(page) or due is not None
        old = box
        if ack:
            box = None
        reject = done = False
        offer = None
        if cancel:
            due = None
            page = []
        elif c.family==LINE:
            start,launch,path,heavy,late,tag = fields
            if due is None and start:
                due = now+(1 if mode=='one' else 2)
                settled = path!=3 and Line((660,1300,1850)[path],1+heavy,2+late).predict()[1]>.5
                sample = tag*2+int(launch and settled)
            elif due==now:
                offer = sample
                due = None
                done = True
        else:
            valid,first,data = fields
            if valid and (first or page):
                if first and mode=='restart':
                    page = []
                page.append(data)
                if len(page)==5:
                    done = True
                    reject = page[0]!=167 or reduce(xor,page)!=0
                    if not reject:
                        offer = sum(page[2:4])%256
                    page = []
        lost = offer is not None and box is not None
        if offer is not None and (not lost or policy=='overwrite'):
            box = offer
        yield tuple(map(int,(busy,done,reject,old is not None,old or 0,lost)))


def material(c,role):
    seed,n = STAGES[role]
    seq = list(drivers(c,seed,n))
    return pack(c,seq,predict(c,seq),seed)
