"""Reachable-state transition coverage under free binary inputs, plus history stress."""
from collections import deque
from itertools import product
from random import Random

from task_families.clocked_services.score import pack
from .design import WATCH

STAGES = {'public':(58,80),'terminal':(4043,1050),'heldout':(798,900)}
RESET = (1,1,1,1,1,1)
ALPHABET = tuple(product(range(2),repeat=6))


def initial(c):
    return (5,False) if c.family==WATCH else ((0,()),False)


def step(c,state,row):
    rst,en,tick,sample,ack,mask = row
    if rst or not en:
        return initial(c),(0,0,0,0)
    core,pending = state
    mode,priority = c.mode.split('_')
    event = False
    if c.family==WATCH:
        # Remaining ticks to expiry, with a separate accepted feed set.
        flag = core<=3
        if tick:
            if sample:
                event = core not in ((3,2,1) if mode=='restart' else (3,2))
                core = 5
            else:
                core -= 1
                if not core:
                    event,core = True,5
    else:
        flag,samples = core
        if tick:
            samples = samples+(sample,) if sample!=flag else ()
            if len(samples)==3:
                event = bool(sample or mode=='both')
                core = sample,()
            else:
                core = flag,samples
    stored = pending
    for operation in (('clear','set') if priority=='set' else ('set','clear')):
        if operation=='clear' and ack:
            stored = False
        if operation=='set' and event:
            stored = True
    return (core,stored),tuple(map(int,(flag,event,pending,pending and not mask)))


def access(c):
    seed = initial(c)
    paths = {seed:()}
    q = deque([seed])
    while q:
        s = q.popleft()
        for row in ALPHABET:
            new,_ = step(c,s,row)
            if new not in paths:
                paths[new] = (*paths[s],row)
                q.append(new)
    return paths


def drivers(c,role):
    seed,n = STAGES[role]
    rng = Random(seed)
    high = (0,1,1,1,0,0)
    low = (0,1,1,0,0,0)
    collision = (0,1,1,1,1,0)
    yield RESET
    if c.family==WATCH:
        yield from (low,high,RESET,collision,low)
    else:
        yield from (high,high,collision,low)
    if role=='terminal':
        for path in access(c).values():
            for row in ALPHABET:
                yield from (RESET,*path,row,low)
    for _ in range(n):
        yield (int(rng.randrange(39)==0),int(bool(rng.randrange(16))),
               int(bool(rng.randrange(5))),int(not rng.randrange(5 if c.family==WATCH else 2)),
               int(not rng.randrange(4)),rng.randrange(2))


def predict(c,seq):
    s = initial(c)
    for row in seq:
        s,out = step(c,s,row)
        yield out


def material(c,role):
    seq = list(drivers(c,role))
    return pack(c,seq,predict(c,seq),STAGES[role][0])
