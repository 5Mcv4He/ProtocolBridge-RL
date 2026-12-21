"""Construct known byte transfers, including a stalled bit and ownership change at commit."""
from itertools import product
from research.phase_iv6.coverage import require
from task_families.clocked_services.score import pack
from . import edge_audit
from .media_entry import MEDIA


def examples(p):
    timing,policy,priority = p.mode.split('_')
    for offset,action,clear in product(range(17),('stall','same','unread','early'),range(2)):
        # Predict from scheduled transaction boundaries, without reassembling the serial stream.
        yield (1,0,0,0,0,0),(0,0,0,0)
        slot,lost = None,0
        for word in (0x712f,0xd684,0x9910):
            for j in range(16):
                ws = int((j+(timing=='delayed'))%16>=8)
                data = (word>>(15-j))&1
                if offset==j and word==0xd684:
                    read = int(action=='stall')
                    yield (0,0,1-ws,1-data,read,0),(int(slot is not None),lost,slot or 0,0)
                    if read:
                        slot = None
                read = int(word==0xd684 and ((j==15 and action=='same') or (j==14 and action=='early')))
                ack = int(word==0xd684 and clear and j==15)
                incoming = j==15
                clash = slot is not None and not read and incoming
                writing = incoming and (not clash or policy=='replace')
                yield (0,1,ws,data,read,ack),(int(slot is not None),lost,slot or 0,int(writing))
                if read:
                    slot = None
                if writing:
                    slot = word
                if ack:
                    lost = 0
                if clash and (not ack or priority=='loss'):
                    lost = 1
            yield (0,0,0,1,0,0),(int(slot is not None),lost,slot or 0,0)


def jobs():
    for p in MEDIA.engine.design.objects():
        if p.family!=MEDIA.engine.design.AUDIO:
            continue
        seq,want = zip(*examples(p))
        require(tuple(MEDIA.engine.Grade.steps.predict(p,seq))==want,'Different mailbox ownership')
        yield p,edge_audit.separate(pack(p,seq,want,902))
