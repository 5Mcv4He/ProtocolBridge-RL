"""Factor two archived burst failures. No changes to trials, tasks or model evidence."""
from argparse import ArgumentParser
from functools import lru_cache
from itertools import product
from pathlib import Path

from research.phase_ii.audit import fingerprint, require
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import freeze
from . import preservation, standard_faults
from .response_recheck import (DATA, PIN, base, consume, design, grouped,
                               ports, replay, workbench)

DEVICE = design.devices(design.design.BURST)[0]
TRIALS = ('vstd-2-v-ee582824534ea6','vstd-5-v-ee582824534ea6')


def originals():
    parents = {x['trial']:x for x in consume.authenticated(DATA/'transfer.jsonl',PIN)}
    docs = {d['slot']['trial']:d for d in replay.documents() if d['slot']['trial'] in TRIALS}
    for trial in TRIALS:
        doc = docs[trial]
        item, src = parents[trial], doc['submission']
        require(item['task']==DEVICE.name==doc['slot']['task'] and item['reward']==0
                and item['source']==fingerprint(src)==doc['audit']['source'], 'Wrong model source')
        yield trial, src


def variant(trial, text, consume_beat, mask_reset):
    def replace(s, old, new):
        require(s.count(old)==1, 'Patch context drift')
        return s.replace(old,new)
    require(trial in TRIALS, 'Unrecognized burst implementation')
    if trial==TRIALS[0]:
        if consume_beat:
            text = replace(text,"more[rid] <= 1'b1;", "more[rid] <= 1'b0;")
        if not mask_reset:
            # Expose the allocation output while keeping validity gated during reset.
            text = replace(text,"owned = rst ? 2'b00 : busy;",'owned = busy;')
            text = replace(text,'valid = beat && owned[rid];','valid = !rst && beat && owned[rid];')
    else:
        if consume_beat:
            text = replace(text,'if (advance0)',"if (advance0 || advance1) more[rid] <= 1'b0;\n    if (advance0)")
        if mask_reset:
            text = replace(text,'assign owned = busy;', "assign owned = rst ? 2'b00 : busy;")
    require(not workbench.BANKS['slots'].engine.Grade(DEVICE).policy(text),'Rejected implementation')
    return text


def prediction(seq, consume_beat, mask_reset):
    """An allocation has an address and either one, two or indefinitely many beats left."""
    state = {}
    for rst, req, tag, two, addr, beat, rid, err in seq:
        bits = sum(1<<k for k in state)
        if rst:
            state.clear()
            yield 0,0,0,0,0 if mask_reset else bits
            continue
        orphan = beat and rid not in state
        last = value = 0
        if beat and not orphan:
            value, remaining = state[rid]
            last = int(err or remaining==1)
            if last:
                del state[rid]
            else:
                state[rid] = (value+4)%256, 1 if consume_beat else None
        ready = int(tag not in state)
        if req and ready:
            state[tag] = addr, 1+two
        yield ready,int(orphan),last,value,bits


@lru_cache(None)
def material(consume_beat,mask_reset):
    # Precondition with one clocked reset. Cold-start is checked separately on original panels.
    cycles = [(1,0,0,0,0,0,0,0)]
    for w in grouped(DEVICE.family)[0]:
        cycles.extend(design.observe(DEVICE.family,w)[0])
    # A fully drained test never asserts reset during legitimate ownership.
    boundary = len(cycles)
    cycles.extend([(0,1,0,1,17,0,0,0), (1,0,0,0,0,0,0,0), (0,0,0,0,0,0,0,0)])
    want = list(prediction(cycles,consume_beat,mask_reset))
    gold = list(design.score.predict(DEVICE,cycles))
    if consume_beat and mask_reset:
        require(want==gold, 'Independent model disagreement')
    tb, vectors, n = base.edge_audit.separate(base.packer.pack(DEVICE,cycles,want,1))
    require(tb.count('if(answer!==actual)')==1,'Monitor drift')
    tb = tb.replace('if(answer!==actual)','if(i>0 && answer!==actual)')
    mismatch = {i for i,(a,b) in enumerate(zip(want,gold,strict=True)) if a!=b}
    reset, release = standard_faults.episodes(vectors,n)
    drained = standard_faults.classify({i for i in mismatch if i<boundary},reset,release)
    cancel = [i-boundary for i in sorted(mismatch) if i>=boundary]
    require(cancel==([] if mask_reset else [1]), 'Unexpected cancellation behavior')
    return (tb,vectors,n), drained, cancel


def jobs():
    for trial, src in originals():
        for progress, mask in product((False,True),repeat=2):
            text = variant(trial,src,progress,mask)
            rtl = ports.strip_comments(text)
            mat, stats, cancel = material(progress,mask)
            info = dict(task=DEVICE.name,control=f'{trial}-{int(progress)}-{int(mask)}',
                        trial=trial,parent=fingerprint(src),original=src==text,
                        progress=progress,mask=mask,source=fingerprint(rtl),bench=fingerprint(mat[0]),
                        vectors=fingerprint(mat[1]),length=mat[2],compared=mat[2]-1,drained=stats,cancel=cancel)
            yield info,mat,rtl


def verify(info,result):
    require(observation(result)==dict(status='pass',observations=info['length']),
            'Predicted fault behavior differs from RTL')


def opened(prefix):
    for info, mat, rtl in jobs():
        result = base.challenge.simulate(prefix,mat,rtl)
        verify(info,result)
        panels = {}
        for stage in design.score.STAGES:
            m = design.score.material(DEVICE,stage)
            bad = preservation.outcomes(prefix,m,rtl)
            panels[stage] = dict(samples=m[2],vectors=fingerprint(m[1]),
                                 **standard_faults.classify(bad,*standard_faults.episodes(m[1],m[2])))
        yield dict(info,panels=panels,**result)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    print(freeze(args.out,opened(args.prefix)))
