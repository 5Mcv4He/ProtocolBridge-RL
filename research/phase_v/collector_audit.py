"""Encoder-driven host stress, independent of the online ACK decoder."""
from functools import lru_cache
from research.phase_iv6.coverage import require
from . import collector,edge_audit


def frames(mode):
    # Deliberately drive Park in the middle of the data and on the return
    # boundary. A missing target drive is a transaction error, not a pause.
    off = (0,0,0,0)
    for ack in range(8):
        last = 5 if mode=='short' and ack!=1 else 38
        for fault in (-1,*range(1,last+2)):
            value = (0xda7a1031*(fault+2)) & 0xffffffff
            expected = (1,0,1,0)
            if fault==-1 or (fault>last and ack!=1):
                if ack==1:
                    expected = (1,0,0,value)
                if ack==2:
                    expected = (1,1,0,0)
            for j in range(last+1):
                data = 1
                if j in (2,3,4):
                    data = (ack>>(j-2))&1
                elif 5<=j<=36:
                    data = (value>>(j-5))&1
                elif j==37:
                    data = (value.bit_count()&1)^int(fault>last)
                if j==0:
                    yield (1,1,1,1),off
                yield ((0,int(j in (0,3,7,last)),int(2<=j<last)^int(fault==j),data),
                       expected if j==last else off)


@lru_cache(maxsize=4)
def material(p):
    seq,ans = zip(*frames(p.mode))
    require(tuple(collector.score.predict(p,seq))==ans,'Independent host disagreement')
    return edge_audit.separate(collector.score.packing.pack(p,seq,ans,2531))
