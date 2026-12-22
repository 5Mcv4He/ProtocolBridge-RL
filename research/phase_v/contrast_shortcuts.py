"""Audit exact reuse and build matched histories with disjoint explanation sets."""
from argparse import ArgumentParser
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from .contrast_cases import key,identity
from .contrast_entry import DATA,Grade,design,require
from .contrast_gate import bench,fingerprint,simulate,observation
from . import consume


def answers(job):
    """All pin/value and latest effective clear tuples for this one history."""
    pair,seq = job.pair,job.given
    require(job.mode=='locate','Fixed history required')
    a,b = pair.traces(seq)
    if a[:-1]!=b[:-1] or a[-1]==b[-1]:
        return set()
    pins = [(name,x,y) for (_,name),x,y in zip(pair.outputs,a[-1],b[-1],strict=True) if x!=y]
    result = set()
    latest = None
    for i,j,k in reversed(list(design.edits(pair,seq))):
        if latest is not None and i<latest:
            break
        if pair.first(design.flip(seq,i,j,k)) is None:
            latest = i
            result.update(pin+(i,pair.inputs[j][1],k) for pin in pins)
    return result


def mutations(job):
    """Try a clear before an assertion. Never change reset or the trace length."""
    seq,p = job.given,job.pair
    for e in design.edits(p,seq):
        yield e,replace(job,given=design.flip(seq,*e))
    for i,row in enumerate(seq[1:],1):
        for j,(width,_) in enumerate(p.inputs[1:],1):
            for k in range(width):
                if not row[j]>>k&1:
                    yield (i,j,k),replace(job,given=design.flip(seq,i,j,k))


def submit(job,response,prefix):
    raw = design.compact(response).encode()
    try:
        parsed = design.parse(job,raw)
    except ValueError:
        result = None
    else:
        result = int(all(design.classify(job,parsed)[0].values()))
    if prefix:
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'stimulus.json'
            path.write_bytes(raw)
            require(Grade(job,prefix).evaluate(path,'terminal')['reward']==result,'Unexpected regrade')
    return result


def reference(job):
    return design.answer(job,job.given)


def challenge(job,solutions):
    for edit,other in mutations(job):
        alt = answers(other)
        if alt and solutions.isdisjoint(alt):
            return edit,other,alt
    return None


@lru_cache(maxsize=1)
def panel():
    originals = [job for job in design.objects() if job.mode=='locate']
    sets = [answers(j) for j in originals]
    require(all(sets),'Unsolvable history')
    return [(j,a,challenge(j,a)) for j,a in zip(originals,sets,strict=True)]


def assay(prefix=None):
    table = panel()
    for job,valid,variant in table:
        pair = job.pair
        stamp = identity(job)
        peers = [(p,v) for p,v,_ in table if p.name!=job.name and p.source()==job.source()]
        # No target specification or behaviour enters selection. Resolve ties
        # by the declared generator order. This assumes exposure to other labels.
        copied = None
        if peers:
            peer,_ = peers[0]
            reward = submit(job,reference(peer),prefix)
            copied = dict(from_problem=identity(peer)['problem'],reward=reward)
        same = [identity(p)['problem'] for p,v,_ in table if p!=job and v==valid]
        overlap = [identity(p)['problem'] for p,v,_ in table if p!=job and not valid.isdisjoint(v)]
        row = dict(problem=stamp['problem'],family=job.family,initial=stamp['initial'],
                   labels=key(sorted(valid)),choices=len(valid),same=same,overlap=overlap,
                   copied=copied,changed=None)
        reverse = replace(job,pair=replace(pair,devices=pair.devices[::-1],observers=pair.observers[::-1]))
        swapped = answers(reverse)
        require(swapped=={(p,y,x,*e) for p,x,y,*e in valid} and not valid.intersection(swapped)
                and reverse.source()==job.source(),'Reversal shortcut')
        require(submit(reverse,reference(job),prefix)==0 and submit(reverse,reference(reverse),prefix)==1,
                'Order not enforced')
        row['reverse_spec'] = fingerprint(reverse.spec())
        if variant:
            (i,j,k),other,alt = variant
            require(other.spec()==job.spec() and len(other.given)==len(job.given),'Nonlocal edit')
            cross = []
            for src,dst in ((job,other),(other,job)):
                value = submit(dst,dict(reference(src),rows=dst.given),prefix)
                require(value!=1 and submit(dst,reference(dst),prefix)==1,'Unseparated histories')
                cross.append(value)
            row['changed'] = dict(problem=identity(other)['problem'],initial=fingerprint(other.source()),
                                  toggle=[i,pair.inputs[j][1],k],labels=key(sorted(alt)),choices=len(alt),
                                  transfer=cross)
        yield row


def jobs():
    for job,valid,variant in panel():
        if not variant:
            continue
        _,other,_ = variant
        histories = []
        for p in (job,other):
            histories.append(p.given)
            histories.extend(design.flip(p.given,*e) for e in design.edits(p.pair,p.given))
        mat,rtl = bench(job.pair,histories)
        yield dict(task=job.name,control='changed',fragments=len(histories),length=mat[2],
                   source=fingerprint(rtl),bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),
                   expect=dict(status='pass',observations=mat[2])),mat,rtl


def variants():
    """The original task name is shared. Address variants by full problem identity."""
    for job,valid,variant in panel():
        pair = job.pair
        reverse = replace(job,pair=replace(pair,devices=pair.devices[::-1],observers=pair.observers[::-1]))
        for role,p in [('original',job),('reversed',reverse),('toggle',variant[1] if variant else None)]:
            if p:
                yield dict(identity(p),relation=role,parent=identity(job)['problem']),p


PIN = '46022b4da282149ef99668e3121098ae2cb52a964267692c65922bb8631fd3a0'
LABELS = 'bfff488163dd8e592d1df89eb8d1110e1a5ee97b03cfe70392cf6f20ba787fb5'


def validate(prefix=None):
    records = consume.authenticated(DATA/'changed-vcs.jsonl',PIN)
    for (info,mat,rtl),r in zip(jobs(),records,strict=True):
        require(info.items()<=r.items() and observation(r)==info['expect']
                and r['compile_exit']==r['run_exit']==0,'Changed schedule mismatch')
        if prefix:
            simulate(mat,rtl,prefix)
    expected = consume.authenticated(DATA/'labels.jsonl',LABELS)
    require(list(assay(prefix))==list(expected),'Label transfer mismatch')


if __name__=='__main__':
    import json
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['list','controls','start','evaluate'])
    parser.add_argument('--problem')
    parser.add_argument('--out',type=Path)
    parser.add_argument('--src',type=Path)
    parser.add_argument('--prefix',type=Path)
    args = parser.parse_args()
    if args.action=='controls':
        validate(args.prefix)
        print('Verified frozen comparisons'+(' and replayed RTL' if args.prefix else ''))
    elif args.action=='list':
        for meta,job in variants():
            print(json.dumps(meta,sort_keys=True))
    else:
        matches = [j for meta,j in variants() if meta['problem']==args.problem]
        if len(matches)!=1:
            parser.error('Specify one problem digest')
        job, = matches
        if args.action=='start' and args.out:
            args.out.mkdir(parents=True)
            (args.out/'spec.md').write_bytes(job.spec().encode())
            (args.out/'stimulus.json').write_bytes(job.source().encode())
        elif args.action=='evaluate' and args.src and args.prefix:
            r = Grade(job,args.prefix).evaluate(args.src,'terminal')
            print(json.dumps(dict(r,problem=args.problem),sort_keys=True))
        else:
            parser.error('Supply --out for start or --src and --prefix for evaluate')
