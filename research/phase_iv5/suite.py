"""Fixed matched RTL benchmark and separate calibration tracks."""
from pathlib import Path
import argparse
import json
import tempfile

from research.phase_iii import observe
from . import matched, consumer, width, diagnosis, faults
from .matched import v, require


def slots(track):
    if track=='standard':
        return list(matched.panel('matched-r1',[1,2,4,6],3,461))
    if track=='width':
        return list(width.allocate('controller',width.STARTS,1,491))
    if track in ('trailer','timing','trim','sweep','guide','distance','terms'):
        return consumer.schedule(track)
    if track=='faults':
        return list(faults.panel())
    if track=='diagnosis':
        return list(diagnosis.panel())
    raise ValueError('Unknown track')


def guided(slot,root,prefix=None):
    """The frozen guide builder returns a bound method. The common auditor passes the judge."""
    from . import guidance
    meta,files,judge,bound = guidance.materialize(slot,root,prefix)
    require(bound.__self__ is judge and bound.__func__ is type(judge).replay,'Wrong replay binding')
    return meta,files,judge,type(judge).replay


def bind(track,trial,destination,prefix=None):
    slot = next((s for s in slots(track) if s['trial']==trial),None)
    require(slot is not None,'Unknown trial')
    from . import trailer,timing,trim,sweep,distance,terms
    if track=='guide':
        return slot,guided(slot,destination,prefix)
    module = dict(terms=terms,distance=distance,timing=timing,trailer=trailer,standard=matched,width=width,trim=trim,
                  sweep=sweep,diagnosis=diagnosis,faults=faults)[track]
    return slot,module.materialize(slot,destination,prefix)


def evaluate(track,trial,src,out,prefix=None):
    with tempfile.TemporaryDirectory() as tmp:
        slot,(meta,_,grader,replay) = bind(track,trial,Path(tmp),prefix)
        out.mkdir(parents=True)
        digest = v.sha(src)
        verdict = grader.grade(src,out/'terminal','terminal')
        require(replay(grader,out/'terminal','terminal',digest)==verdict and v.sha(src)==digest,
                'Inconsistent result')
        return dict(trial=trial,condition=slot['condition'],source=digest,
                    reward=verdict['reward'],category=verdict['category'])


def run(track,trial,root,send,prefix=None):
    """Trusted operator only. Caller supplies metering and model transport."""
    slot,(meta,files,grader,replay) = bind(track,trial,root/'public',prefix)
    job = root/'attempt'
    job.mkdir()
    from . import trim,sweep,guidance
    adapter = dict(terms=guidance,distance=trim,trim=trim,sweep=sweep,guide=guidance).get(track)
    driver = adapter.adapters()[0] if adapter else observe
    driver.run(job,meta,files,grader.grade,slot,send)
    terminal = v.read(job/'terminal.json')
    if v.read(job/'stop.json')['submitted']:
        source = v.sha(job/'session/submission'/meta['deliverable'])
        require(replay(grader,job/'session/terminal','terminal',source)==terminal,
                'Unverified delivery')
        replay(grader,job/'reserved','heldout',source)
    return terminal


def baseline():
    rows = consumer.audit('matched-r1')
    return {key[0]:consumer.report.counts(g) for key,g in
            consumer.report.strata(rows,['activity']).items()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('command',choices=['list','start','evaluate','baseline'])
    cli.add_argument('--track',choices=['standard','width','diagnosis','faults','trailer','timing','trim','sweep','guide','distance','terms'],default='standard')
    cli.add_argument('--trial')
    for name in ('out','src','prefix'):
        cli.add_argument('--'+name,type=Path)
    a = cli.parse_args()
    if a.command=='baseline':
        require(a.track=='standard','Baseline only covers matched RTL')
        print(json.dumps(baseline()))
    elif a.command=='list':
        for s in slots(a.track):
            print(json.dumps(s))
    else:
        require(a.trial and a.out and not a.out.exists(),'Need a trial and fresh destination')
        if a.command=='start':
            bind(a.track,a.trial,a.out)
        else:
            require(a.src and a.src.is_file(),'Provide a candidate file')
            print(json.dumps(evaluate(a.track,a.trial,a.src,a.out,a.prefix)))


if __name__=='__main__':
    main()
