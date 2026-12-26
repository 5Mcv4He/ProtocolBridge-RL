"""Escalation after short legal scan misses. No change to historical scoring."""
from itertools import product
from pathlib import Path
from random import Random
import sys
from .legal import run, vectors

GRID2 = list(product((0,1), (0,1,2,17), (0,1), (0,1)))


def sequences(c, case):
    owner, count, flip, collision = case
    seed = owner*43+count*3+collision
    rand = Random(seed)
    # Annul a compact transaction before phase 2. Restart with an unrelated scan.
    yield (1,1,0,1,1,1,0,1,0,555), (0,0,0,0)
    yield (0,1,0,2,0,0,0,1,0,127), (0,0,127,0)
    yield (1,1,1,2,1,1,65535,1,0,1), (0,0,0,0)
    live = [0,0]
    for addr in (0,1):
        live[addr] = rand.getrandbits(16)
        yield (0,0,0,0,rand.randrange(2),0,0,1,addr,live[addr]),(0,0,*live)
    for transfer in (0,1):
        bank = owner^transfer
        captured = rand.getrandbits(16)
        stream = [1, 0]+[2]*count+[0,3]
        for j,op in enumerate(stream):
            triple = j%3!=1
            bit = rand.randrange(2)
            for phase in range(3 if triple else 1):
                done = not triple or phase==2
                valid = serial = 0
                we = (op==3 and done) or (not done and phase==1)
                dst = bank if collision else 1-bank
                choose = bank if op==1 else bank^1
                value = rand.getrandbits(16)
                mask = captured if op==1 else rand.getrandbits(16)
                updates = {}
                if we:
                    updates[dst] = value
                if done:
                    if op==1:
                        data = [(live[bank]>>k)&1 for k in range(16)]
                    if op==2:
                        valid = 1
                        serial = data.pop(0)
                        data.append(bit)
                    if op==3 and (not c.host_wins or bank not in updates):
                        m = captured if c.snapshot else mask
                        val = live[bank]
                        for k,signal in enumerate(data):
                            if (m>>k)&1:
                                if not c.clear or signal:
                                    val &= ~(1<<k)
                                if signal and not c.clear:
                                    val |= 1<<k
                        updates[bank] = val
                for k,v in updates.items():
                    live[k] = v
                # Vary only the ignored pin cycles within a pair.
                pin = (bit^int(triple))^(flip if phase else 0)
                yield (0,int(triple),phase,op if done else 3-op,pin,choose,mask,int(we),dst,value), (valid,serial,*live)


def material(c):
    return vectors(c,sequences,GRID2)


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]),material)
