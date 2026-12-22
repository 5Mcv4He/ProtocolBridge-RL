"""Directed transaction arithmetic, independent of the step-model implementations."""
from functools import lru_cache
from itertools import product
from types import SimpleNamespace
from . import input_edges
from .input_edges import consume, pairs, pins, require, sim

VERSION = 'control-boundaries-v4'
FAMILIES = {'page_ingress','stereo_mailbox'}


def pages(d):
    idle = (0,)*6
    for flag,broken,seed in product((0,1),(0,1),(0,0x55,0xff)):
        yield (1,0,0,0,0,0),idle
        a,b = seed,0x16
        fields = (0xa7,2,a,b)
        check = 0xa7 ^ 2 ^ a ^ b ^ broken
        for i,x in enumerate(fields):
            yield (0,0,0,1,int(i==0),x),(int(i>0),0,0,0,0,0)
        restart = flag and d.mode.startswith('restart')
        done = int(not restart)
        yield (0,0,0,1,flag,check),(1,done,broken*done,0,0,0)
        put = done*(1-broken)
        yield (0,0,0,0,0,0),(1-done,0,0,put,put*((a+b)&255),0)


def audio(d):
    # Three bytes: one pair and a third byte, which alone cannot publish.
    idle = (0,)*4
    for consume_at,last,left,right in product((22,23,24,None),(0,1),(0xa5,0),(0x34,255)):
        yield (1,0,0,0,0,0),idle
        channels = [0]*8+[1]*8+[last]*8
        ws = channels if d.mode.startswith('direct') else channels[1:]+[0]
        word = left*256+right
        bits = f'{word:016b}01010101'
        for i in range(25):
            present = int(i>=16 and (consume_at is None or i<=consume_at))
            x = (0,int(i<24),ws[i] if i<24 else 0,int(bits[i]) if i<24 else 0,int(i==consume_at),0)
            yield x,(present,0,word*present,int(i==15))


@lru_cache(maxsize=1)
def targets():
    return {d.name:(p.bank,d) for p in pairs() for d in p.devices+p.observers if d.family in FAMILIES}


@lru_cache(maxsize=24)
def material(name,expanded=False):
    bank,d = targets()[name]
    seq,expected = map(list,zip(*(pages(d) if d.family=='page_ingress' else audio(d))))
    if expanded and d.family=='page_ingress':
        xx,yy = map(list,zip(*mailbox(d)))
        seq += xx
        expected += yy
    require([tuple(map(int,x)) for x in bank.engine.Grade(d).steps.predict(d,seq)]==expected,
            'Transaction arithmetic disagrees with predictor')
    if not d.observer:
        return sim.edge_audit.separate(sim.pack(d,seq,expected,1))
    shape = SimpleNamespace(inputs=d.inputs+d.outputs,outputs=[(1,'bad')],observer=False)
    drive = [x+y for x,y in zip(seq,expected,strict=True)]
    return sim.edge_audit.separate(sim.pack(shape,drive,[(0,)]*len(seq),1))


def inspect(name,text,prefix,expanded=False):
    bank,d = targets()[name]
    return sim.run(bank,d,material(name,expanded),text,prefix)


def review(root,prefix,expanded=False):
    source = pins.inputs(root,targets())
    for name,(bank,d) in targets().items():
        for label in bank.engine.design.LEGAL:
            result = inspect(name,d.source(label),prefix,expanded)
            require(result['status']=='pass','Positive control rejected')
            yield dict(result,control=label)
        for r,text in source[name]:
            if r['reward']==1:
                yield dict(inspect(name,text,prefix,expanded),trial=r['trial'],current=r['current_reward'],
                           role=r['study_role'],repair=r['current_repair'])


def fix(name,text,trial):
    if name=='page_ingress_ignore_keep_scoreboard_v1':
        old = "marker_bad_now = (busy && first) ? (din != 8'hA7) : marker_bad;"
        new = 'marker_bad_now = marker_bad;'
    elif name=='stereo_mailbox_direct_replace_clear_scoreboard_v1':
        old = 'if (complete) begin'
        new = "if (take) occupied <= 1'b0;\n    if (complete) begin"
    elif trial=='handoffs-round1-018':
        old,new = 'accepted = end_here','accepted = !cancel && end_here'
    elif trial=='handoffs-round3-006':
        old = 'if (good_page)\n        saved <= offer;'
        new = "if (good_page) begin occupied <= 1'b1; saved <= offer; end"
    elif trial=='media-round3-056':
        old,new = 'if (byte_done) begin',"if (take) occupied <= 1'b0;\n    if (byte_done) begin"
    elif trial=='media-round1-035':
        old,new = 'if (pred_publish) begin',"if (pair_done) have_left <= 1'b0;\n      if (pred_publish) begin"
    else:
        raise ValueError('Unsupported intervention')
    require(text.count(old)==1,'Changed intervention site')
    return text.replace(old,new)


CASES = ('handoffs-round3-046','media-round2-063')


MORE = ('handoffs-round1-018','handoffs-round3-006','media-round3-056','media-round1-035')


def industrial(root,prefix,expanded=False):
    src = pins.inputs(root,targets())
    for bank,d in targets().values():
        for r,text in src[d.name]:
            if r['trial'] not in (MORE if expanded else CASES):
                continue
            mat = material(d.name,expanded)
            for label,program in [('original',text),('edited',fix(d.name,text,r["trial"]))]:
                result = inspect(d.name,program,prefix,expanded)
                require(result['status']==('pass' if label=='edited' else 'counterexample'),'Intervention failed')
                raw = sim.ports.strip_comments(program)
                expected = sim.observation(result)
                yield dict(task=d.name,control=(r["trial"]+"-" if expanded else "")+label,trial=r['trial'],delivery=r['source'],
                           source=pins.rp.fingerprint(raw),bench=result['bench'],vectors=result['vectors'],
                           length=mat[2],expect=expected),mat,raw


def mailbox(d):
    # Commit a known first page if requested. Cancel or acknowledge precisely
    # on the final checksum of the next page. Observe the value one cycle later.
    for occupied,ack,cancel in product((0,1),repeat=3):
        yield (1,0,0,0,0,0),(0,)*6
        for gain in ([4,8] if occupied else [8]):
            live = int(occupied and gain==8)
            for i,byte in enumerate([167,0,gain,1]):
                yield (0,0,0,1,int(i==0),byte),(int(i>0),0,0,live,5*live,0)
            read = int(gain==8 and ack)
            abort = int(gain==8 and cancel)
            lost = live*(1-read)*(1-abort)
            yield (0,abort,read,1,0,167^gain^1),(1,1-abort,0,live,5*live,lost)
        keep = occupied and not ack and (cancel or d.mode.endswith('_keep'))
        payload = 5 if keep else 0 if cancel else 9
        yield (0,0,0,0,0,0),(0,0,0,int(bool(payload)),payload,0)
