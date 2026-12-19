"""Transaction expansion to a post-edge pin oracle, independent of RTL lane selection."""
from pathlib import Path
from random import Random


def schedule(p, role):
    rng = Random({'public':45, 'terminal':248, 'heldout':531}[role])
    idle = (0,)*8
    noise = lambda: (0, 1, rng.randrange(2), rng.randrange(64)*4, rng.getrandbits(32), 15)
    yield (1,1,1,252,17,3,1,1,1), idle
    for wr in (0,1):
        for mask in range(16):
            for failure in ([None,1] if role=='public' else [None,0,1,2,3]):
                lanes = [j for j in range(4) if mask & (1<<j)]
                address = rng.choice([0,252,128,rng.randrange(64)*4])
                data = rng.getrandbits(32)
                word = data.to_bytes(4,'little')
                received = bytearray(4)
                command = (0,1,wr,address,data,mask,1,1,83)
                fault = 0
                for i in lanes:
                    offset = 3-i if p.reverse else i
                    bus = (wr,address+offset,word[i] if wr else 0,0,0,0)
                    yield command, (1,0)+bus
                    yield noise()+(1,1,0), (1,1)+bus
                    for _ in range(rng.randrange(3 if role=='public' else 6)):
                        yield noise()+(0,1,rng.randrange(256)), (1,1)+bus
                    value = rng.randrange(1,256)
                    command = noise()+(1,int(i==failure),value)
                    if i==failure:
                        fault = 1
                        if not p.drain:
                            break
                    elif not wr:
                        received[i] = value
                yield command, (0,0,0,0,0,1,fault,int.from_bytes(received,'little'))
                if not rng.randrange(3):
                    yield (0,0,0,0,0,0,0,1,0), idle
    for phase in (0,1,2):
        yield (0,1,1,16,255,3,0,0,0), (1,0,1,16+3*p.reverse,255,0,0,0)
        for _ in range(phase):
            yield noise()+(0,0,0), (1,1,1,16+3*p.reverse,255,0,0,0)
        yield (1,1,0,0,0,0,1,1,1), idle
        yield (0,0,0,0,0,0,1,0,0), idle


def material(p, role):
    widths = (1,1,1,8,32,4,1,1,8, 1,1,1,8,8,1,1,32)
    rows = []
    for inputs, outputs in schedule(p,role):
        row = ''.join(f'{value:0{size}b}' for size,value in zip(widths,inputs+outputs,strict=True))
        if len(row) != sum(widths):
            raise ValueError('Out of range')
        rows.append(row)
    tb = Path(__file__).with_name('monitor.sv').read_text()
    return tb.replace('N_ROWS',str(len(rows))), '\n'.join(rows)+'\n', len(rows)
