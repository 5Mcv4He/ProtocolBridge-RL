"""Test withdrawal of an occupied word during frame control, with independent expected pins."""
from functools import lru_cache
from itertools import product
from types import SimpleNamespace
from research.phase_ii.audit import fingerprint,require
from research.phase_iv6.coverage import read,digest
from task_families.clocked_services.score import pack
from . import cancellation,consume
from .frames_entry import FRAMES

OBJECTS = {p.name:p for p in FRAMES.engine.design.objects()}


def examples(p):
    # A valid transfer fills an empty device. The following control edge never
    # publishes another word. Occupancy on the *next* edge depends on take only.
    spmi = p.family=='spmi'
    head = 42 if spmi else 146
    pairs = [(37,96),(0,0),(255,255),(109,0),(255,109)]
    idle = (0,)*6
    busy = (1,)+(0,)*5
    commit = (1,1)+(0,)*4
    def signals(octet=0,rst=0,abort=0,take=0,start=0,valid=0):
        pins = (rst,abort,take,start,octet,valid)
        return pins+(1-octet.bit_count()%2,) if spmi else pins
    for (x,y),take,abort,start,selected,valid in product(pairs,(1,0),(0,1),(1,0),(1,0),(0,1)):
        word = x*256+y if p.mode.startswith('swap') else x+y*256
        yield signals(rst=1),idle
        yield signals(head,start=1),idle
        yield signals(x,valid=1),busy
        yield signals(y,valid=1),commit if spmi else busy
        if not spmi:
            n = x+y+(0 if p.mode.startswith('classic') else head)
            fold = (n-1)%255+1 if n else 0
            yield signals(255-fold,valid=1),commit
        yield signals(head if selected else 0,abort=abort,take=take,start=start,valid=valid),(0,0,0,0,1,word)
        accepting = int(start and selected and not abort)
        yield signals(),(accepting,0,0,0,1-take,0 if take else word)


@lru_cache(maxsize=16)
def material(name):
    p = OBJECTS[name]
    rows,want = map(list,zip(*examples(p)))
    require(want==list(FRAMES.engine.Grade.steps.predict(p,rows)),'Independent control disagrees')
    if not p.observer:
        return pack(p,rows,want,42)
    io = SimpleNamespace(inputs=p.inputs+p.outputs,outputs=[(1,'bad')],observer=False)
    drive = [x+y for x,y in zip(rows,want,strict=True)]
    expected = [(0,)]*len(drive)
    # Include a separate faulty stream, flipping one status bit or word payload bit.
    for i,(x,y) in enumerate(zip(rows,want,strict=True)):
        inject = int(i%7==3)
        z = list(y)
        if inject:
            bit = (i//7)%21
            z[min(bit,5)] ^= 1<<max(0,bit-5)
        drive.append(x+tuple(z))
        expected.append((inject,))
    return pack(io,drive,expected,42)


def controls(prefix):
    for p in OBJECTS.values():
        m = material(p.name)
        src = p.source('primary')
        require('else if(take)' in src,'Missing withdrawal')
        bug = src.replace('else if(take)','else if(take && !start && !abort_frame)')
        for kind,text in [('primary',src),('alternate',p.source('alternate')),('gated',bug)]:
            r = cancellation.run(FRAMES,p,m,text,prefix)
            require(r['status']==('counterexample' if kind=='gated' else 'pass'),'Wrong control result')
            if kind=='gated':
                require(r['index']==(5 if p.family=='spmi' else 6),'Incidental mismatch')
            yield dict(r,control=kind)


def audit(rows,base,prefix):
    for r in rows:
        p = OBJECTS.get(r['task'])
        if not p or r['category'] not in ('pass','transition_mismatch'):
            continue
        folder = {'standard':'formal','development':'development'}[r['study_role']]
        doc = consume.single(d for d in read(base/folder/r['window']/'records.jsonl')
                             if d['slot']['trial']==r['trial'])
        src = doc['submission']
        require(r['source']==fingerprint(src) and r['reward']==doc['audit']['reward'],'Delivery drift')
        yield dict(cancellation.run(FRAMES,p,material(p.name),src,prefix),trial=r['trial'],reward=r['reward'])


PIN = '486b2c531b355e0baae9c268691725cdd0fca8be1b8f31df0ee6b7c94f7954ac'
FORMAL = '4068e1d3b96c24149406b72ddb7f0f844e54250582d5b5523539764594f569be'
VERSION = 'receive-boundary-v3'


def gate():
    path = FRAMES.receipts()[0].with_name('withdraw-controls.jsonl')
    require(digest(path)==PIN,'Changed withdrawal controls')
    keys = {(r['task'],r['control']) for r in read(path)}
    require(keys==set(product(OBJECTS,('primary','alternate','gated'))),'Missing withdrawal controls')


def apply(row,src,verdict,prefix):
    p = OBJECTS.get(row['task'])
    if not p:
        return verdict
    gate()
    new = dict(verdict,original_reward=verdict['reward'],method=VERSION)
    if verdict['reward']==1:
        checked = cancellation.run(FRAMES,p,material(p.name),src.read_bytes().decode(),prefix)
        require(checked['source']==digest(src)==verdict['source'],'Different submitted artifact')
        if checked['status']=='counterexample':
            new.update(reward=0,category='frame_withdrawal_mismatch')
    return new
