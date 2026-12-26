"""Prospective falsification of partial preferences under coupled scan transactions."""
from pathlib import Path
from random import Random
import sys
from .legal import run, vectors
from research.phase_vi.assets import require

CASES = tuple(range(32))


def traffic(c,case):
    rand = Random(81405+case)
    live = [0,0]
    yield (1,0,0,3,1,0,0,1,0,111), (0,0,0,0)
    # Two scans, no reset in between, including host writes on intermediate phases.
    for turn in range(2):
        ops = [0,1]+[rand.choice([0,2,2]) for _ in range((case+turn)%9+1)]+[3]
        for op in ops:
            mode = rand.randrange(2)
            for phase in range(1+mode*2):
                last = phase==2*mode
                pin,sel,we,dst = (rand.randrange(2) for _ in range(4))
                data = rand.randrange(65536)
                mask = rand.choice([0,65535,rand.randrange(65536)])
                if not phase:
                    sample = pin^mode
                valid = serial = 0
                next_live = live.copy()
                if we:
                    next_live[dst] = data
                if last:
                    if op==1:
                        addr,held,chain = sel,mask,live[sel]
                    elif op==2:
                        valid = 1
                        chain,serial = divmod(chain+(sample<<16),2)
                    elif op==3 and not (we and addr==dst and c.host_wins):
                        enable = held if c.snapshot else mask
                        old = live[addr]
                        value = old & ~chain if c.clear else chain
                        next_live[addr] = old ^ ((old^value)&enable)
                live = next_live
                yield (0,mode,phase,op if last else rand.randrange(4),pin,sel,mask,we,dst,data),(
                    valid,serial,*live)


def material(c):
    data = vectors(c,traffic,CASES)
    require(len(data[2])<=2048,'Testbench memory limit')
    return data


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]),material)
