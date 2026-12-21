"""Build transaction schedules, then corrupt sampled outputs independently of commands."""
from pathlib import Path
from random import Random
from research.phase_ii.audit import require


def ack(rng,n):
    for i in range(n):
        yield (1,0,0,rng.randrange(2)),0
        yield (0,0,0,i%2),i%2
        for j in range(2*(1+rng.randrange(3))):
            goal = 1-j%2
            delay = (3,10,2,11,0,15,4,7)[i%8] if j==0 else rng.randrange(15)
            end = rng.randrange(1,12) if i%6==5 and j==1 else rng.randrange(12,22)
            flips = {6,8} if i%8==6 else set()
            if i>=8 and i%2:
                flips.update(rng.sample(range(end),2) if end>=2 else [])
            committed = False
            for age in range(end):
                sample = goal ^ int(age<delay) ^ int(age in flips)
                if 3<=age<=9 and sample==goal:
                    committed = True
                allowed = {1-goal} if age<3 else {goal} if age>=10 or committed else {0,1}
                yield (0,int(age==0 and goal),int(age==0 and not goal),sample),int(sample not in allowed)
            if end<12:
                break


def responses(rng,n,swd):
    bank = {}
    for i in range(n):
        if not i%16 or swd and i%7==0:
            bank.clear()
            yield ((1,0,0,1,0) if swd else (1,0,0,0,0,1,0)),0
        if swd:
            value = [0,0xffffffff,1,0x80000000,rng.getrandbits(32)][min(i,4)]
            data = list(map(int,format(value,'032b')[::-1]))
            expected = [None,None,1,0,0,*data,sum(data)%2,None]
        else:
            addr = (i*7)%16
            if i%16:
                for a in (addr,addr^8):
                    byte = rng.randrange(256)
                    bank[a] = byte
                    fault = int(i%9==0)
                    yield (0,1,0,a,byte,fault,0),fault
            data = list(map(int,format(bank.get(addr,0),'08b')))
            expected = [None,*data,1-sum(data)%2,0,None]
        for t,bit in enumerate(expected+[None]*rng.randrange(5)):
            if swd and i%7==6 and t==12:
                break  # The next sample is reset.
            oe = int(bit is not None)
            sample = rng.randrange(2) if bit is None else bit
            if i%3==1 and t==i%len(expected):
                oe ^= 1
            if i%3==2:
                oe ^= int(rng.random()<0.10)
                sample ^= int(rng.random()<0.22)
            if swd:
                events = (0,int(t==0),value if not t else rng.getrandbits(32))
            else:
                events = (0,0,int(t==0),addr if not t else rng.randrange(16),rng.randrange(256))
            mismatch = oe!=int(bit is not None) or (bit is not None and sample!=bit)
            yield (*events,oe,sample),int(mismatch)


def sweep(swd,rng):
    """Inject one observed fault at a time. Include the first released sample."""
    length = 39 if swd else 12
    for offset in range(length):
        for fault in ('drive','data'):
            value = rng.getrandbits(32 if swd else 8)
            if swd:
                yield (1,0,0,1,1),0
                bits = list(map(int,f'{value:032b}'[::-1]))
                expected = [None,None,1,0,0,*bits,value.bit_count()%2,None]
            else:
                yield (1,0,0,0,0,0,0),0
                yield (0,1,0,15,value,0,0),0
                bits = list(map(int,f'{value:08b}'))
                expected = [None,*bits,1-value.bit_count()%2,0,None]
            for t,bit in enumerate(expected):
                flip = t==offset
                enable = int(bit is not None) ^ int(flip and fault=='drive')
                sample = (bit or 0) ^ int(flip and fault=='data')
                event = ((0,int(not t),value if not t else value^0xffffffff) if swd
                         else (0,0,int(not t),15 if not t else 0,0))
                yield (*event,enable,sample),int(flip and (fault=='drive' or bit is not None))


def stream(c,role):
    rng = Random({'public':1507,'terminal':2543,'heldout':3911}[role])
    n = 20 if role=='public' else 192
    if c.name=='ack_window':
        yield from ack(rng,n)
    else:
        require(c.name in ('swd_score','rffe_return'),'Unknown observer')
        swd = c.name=='swd_score'
        yield from responses(rng,n,swd)
        if role!='public':
            yield from sweep(swd,rng)


def material(c,role):
    widths = [1]+[w for _,w in c.ports]
    total = offset = sum(widths)
    wires = []
    for width in widths:
        wires.append(f'stimulus[{offset-1}:{offset-width}]')
        offset -= width
    rows = []
    for values,alarm in stream(c,role):
        row = ''.join(f'{x:0{w}b}' for x,w in zip(values,widths,strict=True))
        require(len(row)==total and alarm in (0,1),'Bad vector')
        rows.append(row+str(alarm))
    require({r[-1] for r in rows}=={'0','1'},'Vacuous alarm')
    tb = Path(__file__).with_name('monitor.sv').read_text()
    tb = tb.replace('COUNT',str(len(rows))).replace('WIDTH',str(total)).replace('PORTS',','.join(wires))
    return tb,'\n'.join(rows)+'\n',len(rows)
