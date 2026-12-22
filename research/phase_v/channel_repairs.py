"""Isolate two byte-boundary failures in development submissions. Operator use only."""
from argparse import ArgumentParser
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import digest,freeze,require
from . import channel_release as review, semantics, stereo_gate
from .channel_change import sim, targets

# Interventions are tied to archive identities. Never apply them to arbitrary submissions.
OWNERS = {'round1-006':'channel_q','round1-019':'channel','round2-012':'channel_q',
          'round1-051':'channel_q','round1-128':'channel','round1-126':'channel_owner',
          'round1-094':'last_ws'}
NEXT = {
    'round1-005': ('ws != prev_channel || (left_done || right_done)','ws != prev_channel'),
    'round3-123': ("bit_count <= 3'd1;", "bit_count <= new_run ? 3'd1 : 3'd0;"),
    'round2-058': ("count <= 4'd1;", "count <= change ? 4'd1 : 4'd0;"),
}


def edit(trial,text):
    key = trial.removeprefix('media-')
    if key in OWNERS:
        lines = [x for x in text.splitlines() if "= valid &&" in x and "3'd7" in x]
        line, = lines
        old,new = line,line.replace('valid &&',f'valid && (ws == {OWNERS[key]}) &&')
    else:
        old,new = NEXT[key]
    require(text.count(old)==1,'Unknown intervention')
    return text.replace(old,new)


def tasks():
    current = review.gate.V
    repo = review.gate.release
    scope = dict(current.validate()[0]['scope'],manifest=current.manifest,
                 formal_index=repo.FORMAL.relative_to(repo.DATA),extra_index=repo.EXTRA.relative_to(repo.DATA))
    wanted = {r['trial']:r for r in review.records('changes') if r.get('prior') and
              r['role']=='development' and r['status']=='counterexample'}
    require(set(wanted)=={'media-'+k for k in OWNERS.keys()|NEXT.keys()},'Changed repair cohort')
    for _,doc in review.gate.diversity.documents(repo.DATA,scope):
        t = doc['slot']['trial']
        if t not in wanted:
            continue
        row = wanted.pop(t)
        src = doc['submission']
        bank,d = targets()[row['task']]
        require(doc['slot']['task']==d.name and doc['audit']['reward']==1 and
                review.gate.fingerprint(src)==row['source'],'Changed archived parent')
        meta = semantics.identity(d.spec(),'target.sv',src,d.family,review.gate.VERSION,d.name,'repair',[t])
        yield dict(meta,trial=t,task=d.name,starter=row['source'],partition='diagnostic'),bank,d,src
    require(not wanted,'Missing repairs')


def score(job,src,prefix):
    meta,bank,d,_ = job
    grade = bank.engine.Grade(d,prefix)
    pin = digest(src)
    checks = {}
    for stage in ('terminal','heldout'):
        raw = grade.evaluate(src,stage)
        require(pin==raw['source_sha256']==digest(src),'Changed delivery')
        checks[stage] = raw['category']
        if raw['reward']!=1:
            return dict(problem=meta['problem'],source=pin,checks=checks,reward=raw['reward'])
    result = review.apply(dict(task=d.name),src,dict(raw,source=pin),prefix)
    checks[review.gate.VERSION] = result['category']
    return dict(problem=meta['problem'],source=pin,checks=checks,reward=result['reward'])


def controls(prefix):
    with TemporaryDirectory() as tmp:
        src = Path(tmp)/'target.sv'
        for job in tasks():
            meta,bank,d,raw = job
            row = {}
            for name,text in [('original',raw),('edited',edit(meta['trial'],raw)),
                              *[(k,d.source(k)) for k in bank.engine.design.LEGAL]]:
                src.write_bytes(text.encode())
                row[name] = score(job,src,prefix)
            require(row['original']['checks'].get(review.gate.VERSION)==review.gate.LABEL and
                    all(row[k]['reward']==1 for k in bank.engine.design.LEGAL),'Control mismatch')
            yield dict(meta,controls=row)


@lru_cache(maxsize=1)
def inputs():
    return [tick for w in stereo_gate.design.programs() for tick in stereo_gate.design.observe(w)[0]]


@lru_cache(maxsize=16)
def material(name):
    bank,d = targets()[name]
    ticks = inputs()
    want = list(bank.engine.Grade(d).steps.predict(d,ticks))
    return sim.edge_audit.separate(sim.pack(d,ticks,want,1))


def sweep(root,prefix):
    for name,(bank,d) in targets().items():
        for label in bank.engine.design.LEGAL:
            r = sim.run(bank,d,material(name),d.source(label),prefix)
            require(r['status']=='pass','Control failed')
            yield dict(r,control=label)
    changed = {m['trial']:edit(m['trial'],raw) for m,_,_,raw in tasks()}
    for r,src in review.gate.inputs(root):
        bank,d = targets()[r['task']]
        key = r['trial']
        mat = material(d.name)
        yield dict(sim.run(bank,d,mat,src,prefix),trial=key,variant='original')
        if key in changed:
            yield dict(sim.run(bank,d,mat,changed.pop(key),prefix),trial=key,variant='edited')
    require(not changed,'Missing interventions')


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path)
    cli.add_argument('action',choices=['start','score','audit','sweep'])
    cli.add_argument('out',type=Path)
    cli.add_argument('--trial')
    cli.add_argument('--src',type=Path)
    a = cli.parse_args()
    if a.action=='audit':
        print(freeze(a.out,controls(a.prefix)))
    elif a.action=='sweep':
        print(freeze(a.out,sweep(a.src,a.prefix)))
    else:
        job = review.consume.single(j for j in tasks() if j[0]['trial']==a.trial)
        if a.action=='start':
            a.out.mkdir(parents=True)
            (a.out/'spec.md').write_text(job[2].spec())
            (a.out/'target.sv').write_text(job[3])
        else:
            print(freeze(a.out,[score(job,a.src,a.prefix)]))
