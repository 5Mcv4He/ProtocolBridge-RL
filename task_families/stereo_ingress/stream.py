"""A word-driven oracle. The independent hardware monitor sees serial pins only."""
from random import Random
from research.phase_ii.audit import require
from .contract import INPUTS


def traffic(role):
    """Each block starts with a reset, a selected fill, a collision and a draining slot."""
    seed = {'public':104,'terminal':523,'heldout':1157}[role]
    rng = Random(seed)
    blocks = [(r,t,p,c) for r in range(2) for t in range(2)
              for p in range(2) for c in range(2)]
    rng.shuffle(blocks)
    for right,take,protect,clear in blocks:
        # Signals for first-bit ownership, control changes, and a mid-slot cancellation.
        for n in range(6):
            ch = right ^ (n%2==0)
            addr = ch ^ (n==4)
            value = rng.randrange(256)
            for i in range(8):
                yield dict(rst=int(n==0 or (n==3 and i==3)),
                           pos=i,channel=int(ch),word=value,
                           select=addr if i==0 else (1-addr if i==7 else rng.randrange(2)),
                           take=take if n==2 and i==7 else int(n==5 and i==1),
                           protect=protect if i==7 else rng.randrange(2),
                           clear=clear if i==7 else int(n==5 and i==3))
    for n in range({'public':8,'terminal':60,'heldout':72}[role]):
        value = rng.randrange(256)
        for i in range(8):
            yield dict(rst=int(rng.randrange(40)==0),pos=i,channel=n%2,word=value,
                       select=rng.randrange(2),take=int(rng.randrange(16)==0),
                       protect=rng.randrange(2),clear=int(rng.randrange(10)==0))


def sequence(c,role):
    saved = live = flag = prev = 0
    queue = []
    for i,event in enumerate(traffic(role)):
        e = event
        first,last = int(e['pos']==0),int(e['pos']==7)
        ws = e['channel'] ^ (last & c.lag)
        bit = (e['word']>>(7-e['pos']))&1
        pins = (e['rst'],first,last,ws,prev,e['select'],saved,live,int(bool(queue)),
                e['take'],e['protect'],flag,e['clear'])
        prev = ws
        write = lost = 0
        if e['rst']:
            saved = live = flag = 0
            queue.clear()
        else:
            if first:
                saved = e['select']
                live = 1
            if queue and e['take']:
                queue.pop()
            if last and live and saved==e['channel']:
                lost = int(bool(queue))
                retain = c.retention=='drop' or (c.retention=='guard' and e['protect'])
                if not lost or not retain:
                    queue[:] = [e['word']]
                    write = 1
            if e['clear']:
                flag = 0
            if lost and not (c.clear_wins and e['clear']):
                flag = 1
        require(len(pins)==len(INPUTS),'Pin count')
        yield pins,bit,(saved,write,flag),queue[0] if queue else None
