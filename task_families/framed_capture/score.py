"""Compute externally visible commits from assembled lists of samples."""
from functools import reduce
from operator import xor
from random import Random

from task_families.clocked_services.score import pack
from .design import AUDIO

STAGES = {'public':(67,5),'terminal':(401,61),'heldout':(1741,53)}


def drivers(c,seed,n):
    rng = Random(seed)
    if c.family==AUDIO:
        delayed = c.mode.startswith('delayed')
        yield 1,0,0,0,0,0
        for pair in range(n+4):
            for index in range(16):
                if (pair==0 and index==3) or (pair>=4 and not rng.randrange(5)):
                    yield 0,0,1,0,0,0
                channel = int(8<=index+delayed<16)
                flag = index==15
                yield (0,1,channel,(index+pair)%2 if pair<4 else rng.getrandbits(1),
                       int(flag and pair%4==2),int(flag and pair%4==1))
        # Both alignments see an unread collision during clear with
        # distinct before/after payloads, even on the opposite waveform.
        for lag in (0,1):
            yield 1,0,0,0,0,0
            for word in (0x179a,0x28d4,0x931a):
                for j in range(16):
                    yield (0,1,int(8<=j+lag<16),(word>>(15-j))&1,
                           int(word==0x931a and j==15),int(word==0x28d4 and j==15))
        for i in range(32*n):
            yield (int(rng.randrange(47)==0),*(rng.getrandbits(1) for _ in range(5)))
    else:
        yield 1,1,0,1,29
        for frame in range(n+5):
            for i in range(15):
                if (not frame and i==1) or (frame>=5 and not rng.randrange(4)):
                    yield 0,0,0,1,254
                sof = int(i==0 or (frame%4==1 and i==6))
                end = int(i%5==4)
                if (frame%4==2 and i==4) or (frame%4==3 and i==11):
                    end ^= 1
                yield 0,1,sof,end,rng.getrandbits(8)
        for i in range(n*24):
            yield (int(rng.randrange(41)==0),rng.getrandbits(1),int(rng.randrange(9)==0),
                   rng.getrandbits(1),rng.getrandbits(8))


def predict(c,seq):
    a,b,cfg = c.mode.split('_')
    if c.family==AUDIO:
        for rst,valid,ws,sd,take,clear in seq:
            if rst:
                saved = slot = None
                lost = prior = channel = 0
                bits = []
                yield 0,0,0,0
                continue
            old = (int(slot is not None),int(lost),slot or 0)
            if take:
                slot = None
            collision = publish = False
            if valid:
                selected = ws if a=='direct' else prior
                prior = ws
                if selected!=channel:
                    channel,bits = selected,[]
                bits.append(str(sd))
                if len(bits)==8:
                    byte = int(''.join(bits),2)
                    bits = []
                    if channel==0:
                        saved = byte
                    elif saved is not None:
                        collision = slot is not None
                        if not collision or b=='replace':
                            slot = saved*256+byte
                            publish = True
                        saved = None
            if clear:
                lost = False
            if collision and (not clear or cfg=='loss'):
                lost = True
            yield *old,int(publish)
    else:
        for rst,valid,sof,eol,pixel in seq:
            if rst:
                frame = None
                yield 0,0,0,0
                continue
            active = int(frame is not None)
            bad = complete = value = 0
            if valid:
                if sof and (frame is None or a=='restart'):
                    frame = []
                    line = []
                if frame is not None:
                    line.append(pixel)
                    if eol != (len(line)==5):
                        bad = 1
                        line = []
                        if cfg=='cancel':
                            frame = None
                    elif eol:
                        frame.extend(line)
                        line = []
                        if len(frame)==15:
                            value = sum(frame)%256 if b=='sum' else reduce(xor,frame)
                            frame = None
                            complete = 1
            yield active,bad,complete,value


def material(c,role):
    seed,n = STAGES[role]
    seq = list(drivers(c,seed,n))
    return pack(c,seq,predict(c,seq),seed)
