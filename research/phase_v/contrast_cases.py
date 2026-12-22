"""Measure shortcut success and validate every assignment against solved controls."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import freeze,require
from .contrast_gate import Grade,design,fingerprint
from .semantics import key


def probes(job):
    p = job.pair
    good = design.example(job)
    rows = good['rows']
    yield 'correct',good,1
    yield 'swapped',dict(good,a=good['b'],b=good['a']),0
    yield 'copied',dict(good,b=good['a']),0
    # A real neutralizing edit on an earlier cycle is insufficient.
    i,j,k = design.witness(p,rows,False)
    early = dict(good,clear=[i,p.inputs[j][1],k])
    yield 'earliest',early,int(i==good['clear'][0])
    if job.mode=='reduce':
        yield 'unreduced',design.answer(job,job.given),0
    if job.mode=='generate':
        # A different valid construction: insert a quiescent cycle between
        # resets only when it respects the single reset and produces a witness.
        extended = (rows[0],(0,)*len(p.inputs),*rows[1:])
        if p.first(extended)==len(extended)-1:
            yield 'leading_idle',design.answer(job,extended),1


def identity(job):
    data = dict(version=design.VERSION,task=job.name,mode=job.mode,family=job.family,
                spec=fingerprint(job.spec()),initial=fingerprint(job.source()),
                sources=list(job.pair.parents),partition='diagnostic')
    return dict(data,problem=key(data))


def inspect(job,prefix=None):
    hits = {}
    for name,data,outcome in probes(job):
        raw = design.compact(data).encode()
        parsed = design.parse(job,raw)
        facts,fragments = design.classify(job,parsed)
        require(all(facts.values())==bool(outcome),'Missed or spuriously rejected control')
        if prefix and name in ('correct','swapped','leading_idle','unreduced'):
            with TemporaryDirectory() as tmp:
                src = Path(tmp)/'stimulus.json'
                src.write_bytes(raw)
                r = Grade(job,prefix).evaluate(src,'terminal')
                require(r['reward']==outcome and r['coverage']==facts,'Grade drift')
        hits[name] = dict(reward=outcome,violations=sorted(k for k,v in facts.items() if not v),
                          fragments=len(fragments),source=fingerprint(raw.decode()))
    return dict(identity(job),checks=hits)


def blind(pair):
    # Input rows only. Clear the earliest or latest asserted non-reset bit.
    # Count action success conditional on the trace; no credit for pin prediction.
    seq = design.reduce_rows(pair,pair.seed())
    active = list(design.edits(pair,seq))
    valid = [e for e in active if pair.first(design.flip(seq,*e)) is None]
    best = max(e[0] for e in valid)
    results = {}
    for name,e in [('first',active[0]),('last',active[-1])]:
        results[name] = dict(neutral=e in valid,qualified=e in valid and e[0]==best)
    return dict(family=pair.devices[0].family,cycles=len(seq),seed=len(pair.seed()),
                neutral=len(valid),choices=len(active),latest=best,heuristics=results)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',required=True,type=Path)
    args = cli.parse_args()
    args.out.mkdir(parents=True)
    print(freeze(args.out/'heuristics.jsonl',[blind(p) for p in design.pairs()]),flush=True)
    print(freeze(args.out/'controls.jsonl',[inspect(j,args.prefix) for j in design.objects()]))
