"""Offline audit of frame restart and mailbox ownership on serial completion."""
from argparse import ArgumentParser
from itertools import product
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze,read,require
from task_families.clocked_services.score import pack
from . import audio_edges,cancellation,consume,edge_audit,suite
from .media_entry import MEDIA


def stimuli():
    # Every run starts at reset. Exercise an old EOL, a conflicting EOL and invalid SOF.
    for pos,blank,end,sof in product(range(1,16),range(2),range(2),range(2)):
        yield 1,1,1,1,241
        for i in range(pos):
            yield 0,1,int(i==0),int(i%5==4),(237+37*i)%256
        if blank:
            yield 0,0,1,1-end,255
        yield 0,1,sof,end,130
        # Try completing both an interrupted and a restarted frame, then resynchronize.
        for i in range(31):
            yield 0,1,int(i==16),int(i%5==3 if i<16 else i%5==0),(29*i+pos)%256


def independent(p,seq):
    """A fixed slot map with a rollback offset instead of the original two lists."""
    restart,op,recover = p.mode.split('_')
    slot = None
    pixels = [None]*15
    for rst,valid,sof,eol,value in seq:
        active = int(not rst and slot is not None)
        fault = final = result = 0
        if rst:
            slot = None
        elif valid:
            if sof and (slot is None or restart=='restart'):
                slot = 0
            if slot is not None:
                if eol!=(slot in (4,9,14)):
                    fault = 1
                    slot = None if recover=='cancel' else slot-slot%5
                else:
                    pixels[slot] = value
                    slot += 1
                    if slot==15:
                        for pixel in pixels:
                            result = (result+pixel)&255 if op=='sum' else result^pixel
                        slot = None
                        final = 1
        yield active,fault,final,result


def jobs():
    yield from audio_edges.jobs()
    seq = list(stimuli())
    for p in MEDIA.engine.design.objects():
        if p.family!=MEDIA.engine.design.VIDEO:
            continue
        want = list(independent(p,seq))
        require(want==list(MEDIA.engine.Grade.steps.predict(p,seq)) and
                any(y[2] for y in want) and any(y[1] for y in want),'No independent agreement')
        yield p,edge_audit.separate(pack(p,seq,want,455))


def controls(prefix):
    for p,m in jobs():
        reference = p.source('forward')
        # Changing the frame start priority is meaningful for both restart and ignore.
        switched = reference.replace('assign fresh = sof && '+("1'b1" if p.mode.startswith('restart') else '!running'),
                                     'assign fresh = sof && '+('!running' if p.mode.startswith('restart') else "1'b1"))
        if p.family==MEDIA.engine.design.AUDIO:
            switched = reference.replace('&& occupied && !take;', '&& occupied;')
        for kind,src in [('forward',reference),('reverse',p.source('reverse')),('priority',switched)]:
            r = cancellation.run(MEDIA,p,m,src,prefix)
            require(r['status']==('counterexample' if kind=='priority' else 'pass'),'Priority control drift')
            if kind=='priority':
                require(set(r['actual'])<={'0','1'},'Indeterminate error')
            yield dict(r,control=kind)


def audit(rows,base,prefix):
    targets = {p.name:(p,m) for p,m in jobs()}
    seen = set()
    for r in rows:
        if r['task'] not in targets or r['category'] not in ('pass','transition_mismatch'):
            continue
        p,m = targets[r['task']]
        folder = 'formal' if r['study_role']=='standard' else 'development'
        docs = read(base/folder/r['window']/'records.jsonl')
        doc = consume.single(d for d in docs if d['slot']['trial']==r['trial'])
        src = doc['submission']
        require(fingerprint(src)==r['source'] and doc['audit']['reward']==r['reward']
                and r['trial'] not in seen,'Changed frame submission')
        seen.add(r['trial'])
        yield dict(cancellation.run(MEDIA,p,m,src,prefix),trial=r['trial'],reward=r['reward'])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    parser.add_argument('--root',type=Path)
    parser.add_argument('--sha256')
    a = parser.parse_args()
    data = audit(consume.rows(a.root,a.sha256,phase='V'),suite.ROOT,a.prefix) if a.root else controls(a.prefix)
    print(freeze(a.out,data))
