"""The new line may start while the receiver is still finishing the old one."""
from functools import lru_cache
from pathlib import Path

from . import score


def probes(c,role):
    """Construct a single active pixel plus a width change and aligned receiver.

    Only bit 16..23 can differ. No preceding comparison means fresh equals
    the existence of the one possible data error. Include the converse
    direction to expose missing alerts as well as spurious ones.
    """
    key = {'public':0,'terminal':1,'heldout':2}[role]
    for variant in range(4):
        for wide in (0,1):
            yield (1,1,0,0,0,0,0,1,0,0,0,0),(0,0)
            value = (0x483229*key+0x14091*variant)&0xffffff
            yield (0,1,wide,0,1,1,value,1,0,0,0,0),(0,0)
            for _ in range(c.depth-1):
                yield (0,1,wide,0,1,0,0,1,0,0,0,0),(0,0)
            for _ in range((variant+key)%4):
                yield (0,0,1-wide,0,0,1,0,0,0,0,1,0),(0,0)
            dst = value^(1<<(16+(2*variant+key)%8))
            flag = int(wide or not c.adaptive)
            yield (0,1,1-wide,0,0,0,0,1,0,1,1,dst),(flag,flag)


def trace(c,role):
    yield from score.trace(c,role)
    yield from probes(c,role)


@lru_cache(maxsize=24)
def material(c,role):
    _,original,n = score.material(c,role)
    widths = (1,1,1,1,1,1,24,1,1,1,1,24,3,1)
    extension = [''.join(format(x,f'0{w}b') for x,w in zip(row+obs,widths,strict=True))
                 for row,obs in probes(c,role)]
    count = n+len(extension)
    testbench = Path(__file__).with_name('monitor.sv').read_text().replace('N_ROWS',str(count))
    return testbench,original+'\n'.join(extension)+'\n',count
