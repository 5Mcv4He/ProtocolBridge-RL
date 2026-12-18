"""Independent decoding of one measured, oversampled three-node LIN profile."""
from dataclasses import dataclass
from research.phase_ii.audit import require


@dataclass(frozen=True)
class Frame:
    identifier: int
    publisher: int
    payload: bytes
    checksum: int


def protected(i):
    require(type(i) is int and 0<=i<60,'Outside application ID profile')
    bits = [(i>>b)&1 for b in range(6)]
    a,b,c,d,e,f = bits
    return i | ((a^b^c^e)<<6) | ((1^b^d^e^f)<<7)


def enhanced(pid, payload):
    total = pid
    for b in payload:
        total += b
        if total>=256:
            total -= 255
    return 255-total


def decode(drives, *, stop_at_sample=False):
    """Input one (TX0, TX1, TX2) tuple per sample. 16 samples/bit, 8N1."""
    bus = []
    owner = []
    for row in drives:
        require(len(row)==3 and set(row)<={0,1},'Unknown line')
        require(sum(row)>=2,'Dominant overlap')
        bus.append(min(row))
        owner.append(None if min(row) else row.index(0))
    frames = []
    publisher = None
    words = []
    t = 0

    def finish():
        require(4<=len(words)<=11,'Missing or excessive response')
        sync,pid,*payload,check = words
        require(sync==85,'Bad synchronization')
        require(pid==protected(pid&63),'PID parity')
        require(enhanced(pid,payload)==check,'Checksum')
        frames.append(Frame(pid&63,publisher,bytes(payload),check))

    while t<len(bus):
        if bus[t]:
            t += 1
            continue
        start = t
        while t<len(bus) and bus[t]==0:
            t += 1
        if t-start>=208:
            if publisher is not None:
                finish()
            require(t-start==208 and set(owner[start:t])=={0},'Break width or driver')
            require(t+16<=len(bus) and all(bus[t:t+16]),'Break delimiter')
            publisher = -1
            words = []
            continue
        # A stopped monitor may end after the last stop-bit center. Never pad the tail.
        observed = min(160,len(bus)-start)
        require(publisher is not None and observed>=(153 if stop_at_sample else 160),
                'Missing break or short word')
        bits = bus[start+8:start+160:16]
        require(not bits[0] and bits[-1],'Framing')
        require(all(bus[start+i]==bits[i//16] for i in range(observed)),'Unstable bit')
        if len(words)==2:
            publisher = owner[start]
        driver = 0 if len(words)<2 else publisher
        require(set(owner[start:start+160])-{None}=={driver},'Wrong driver')
        words.append(sum(bit<<i for i,bit in enumerate(bits[1:9])))
        t = start+160
    require(publisher is not None,'Empty recording')
    finish()
    return frames


def capture(lines, *, stop_at_sample=False):
    rows = []
    length = None
    for line in lines:
        if line.startswith('PB_LINE '):
            _,tick,time,bits = line.split()
            require(length is None and len(bits)==8 and not set(bits)-{'0','1'}
                    and int(time)==1562000+(int(tick)-1)*3124000, 'Clock or logic')
            tick = int(tick)
            require(tick>(rows[-1][0] if rows else 0) and tick<=1000000,'Capture index')
            rows.append((tick,tuple(map(int,bits))))
        if line.startswith('PB_LINE_END '):
            require(length is None,'Duplicate finish')
            length = int(line.split()[1])
    require(rows and rows[0][0]==1 and length and rows[-1][0]<=length<=1000000,
            'Incomplete capture')
    drives = []
    prior = 1
    for (a,row),b in zip(rows,[i for i,_ in rows[1:]]+[length+1]):
        reset,x,y,z,l,m,n,fault = row
        tx = (x,y,z)
        require(not fault and (not reset or min(tx)), 'Unsupported mode')
        require(l==m==n==prior and (b==a+1 or l==min(tx)), 'Return path')
        prior = min(tx)
        drives.extend([tx]*(b-a))
    return decode(drives,stop_at_sample=stop_at_sample)
