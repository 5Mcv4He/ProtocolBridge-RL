"""Bind supplemental simulation receipts and turn disproven awards into repair exercises."""
from argparse import ArgumentParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import digest,freeze,require
from . import (boundary_release as review, clocked_audit, consume, contrast_results,
               escape_entry, industrial, overlap, semantics, snapshots)

V = snapshots.BOUNDARIES
gate = review.gate


def reduced():
    rows = consume.authenticated(V.directory/'reduced.jsonl',
        '936318bcdee0eddcab84b02d8f478fdbd6a136e7cb15c5b5e64e636a1db96b22')
    return list(rows)


def industry(root):
    old = clocked_audit.frozen('industry')[0]
    prior = consume.single(consume.authenticated(snapshots.MONITOR.directory/'industry.jsonl',
          '609e7f72daf0d3fe70eec9c8fd235d5bb9374f615f50c0a2877f6aa576e3a1be'))
    updates = consume.single(consume.authenticated(industrial.ROOT/'results/industry-update.jsonl',prior['previous']))
    original = consume.single(consume.authenticated(industrial.ROOT/'results/industry.jsonl',updates['original']))
    submitted = {r['trial']:r['source'] for r in consume.rows(root,V.current,phase='V') if r['submitted']}
    ids = set(prior['added']+updates['response_trials']+original['sample']['trials']+old['added'])
    for r in consume.authenticated(snapshots.CONTRAST.directory/'submitted.jsonl',contrast_results.SUBMITTED):
        ids.update(r['files'])
    require(len(ids)==old['trial_bound'] and len({submitted[t] for t in ids})==old['linked_files'],'Prior mismatch')
    events,roles = [],{'escape':set(),'original':set(),'edited':set()}
    for (meta,_,_),r in zip(escape_entry.jobs(),escape_entry.evidence('industrial'),strict=True):
        require(submitted[r['trial']]==r['delivery'],'Changed monitor')
        roles['escape'].add(r['trial'])
        events.extend(clocked_audit.check_event(meta,r))
    for name in ('windows-vcs','combined-vcs'):
        for r in review.records(name):
            require(submitted[r['trial']]==r['delivery'],'Changed boundary case')
            roles[r['control'].split('-')[-1]].add(r['trial'])
            events.extend(clocked_audit.check_event(dict(expect=r['expect']),r))
    require(roles['original']==roles['edited']==set(V.validate()[0]['changes']) and
            len(roles['escape'])==66 and len(events)==156,'Incomplete verification')
    unique = {}
    for meta in reduced():
        unique.setdefault((meta['delivery'],meta['vectors']),meta)
    receipts = consume.authenticated(V.directory/'reduced-vcs.jsonl',
          '25c730e00bdec962277d29a117282edf2146e8bce960017d8d5e19624d7290fd')
    roles['reduced'] = set()
    for meta,r in zip(unique.values(),receipts,strict=True):
        require(submitted[r['trial']]==r['delivery'],'Changed checker')
        events.extend(clocked_audit.check_event(meta,r))
        roles['reduced'].add(r['trial'])
    require(len(roles['reduced'])==9 and len(events)==174,'Incomplete reduction')
    added = sorted(set().union(*roles.values())-ids)
    ids.update(added)
    extra = industrial.tally(events)
    total = dict(old['total'])
    for tool,values in extra.items():
        total[tool] = {k:round(v+total[tool][k],4) for k,v in values.items()}
    return dict(total=total,increment=extra,linked_files=len({submitted[t] for t in ids}),
                added=added,submissions=len(submitted),trial_bound=len(ids),root=V.current,
                roles={k:sorted(v) for k,v in roles.items()})


def repairs():
    wanted = V.validate()[0]['changes']
    parents = {r['trial']:r for r in review.records('combined') if r.get('trial') in wanted}
    for trial in wanted:
        r = parents[trial]
        require(r['role']=='development' and r['status']=='counterexample','Parent drift')
        bank,d = gate.targets()[r['task']]
        spec = d.spec()
        yield trial,r,bank,d,spec


def tasks():
    scope = dict(review.BASE.validate()[0]['scope'],manifest=review.BASE.manifest,
                 formal_index=gate.pins.rp.release.FORMAL.relative_to(gate.pins.rp.release.DATA),
                 extra_index=gate.pins.rp.release.EXTRA.relative_to(gate.pins.rp.release.DATA))
    selected = {row[0]:row[1:] for row in repairs()}
    for _,doc in gate.pins.diversity.documents(gate.pins.rp.release.DATA,scope):
        t = doc['slot']['trial']
        if t not in selected:
            continue
        r,bank,d,spec = selected.pop(t)
        src = doc['submission']
        require(doc['slot']['task']==d.name and doc['audit']['reward']==1 and
                gate.pins.rp.fingerprint(src)==r['source'],'Misbound parent')
        meta = semantics.identity(spec,'target.sv',src,d.name,gate.VERSION,d.name,'repair',[t])
        yield dict(meta,trial=t,task=d.name,starter=r['source'],partition='diagnostic'),bank,d,spec,src
    require(not selected,'Missing parent')


def score(job,src,prefix):
    meta,bank,d,_,_ = job
    grader = bank.engine.Grade(d,prefix)
    pin = digest(src)
    checks = {}
    for stage in ('terminal','heldout'):
        raw = grader.evaluate(src,stage)
        require(pin==raw['source_sha256']==digest(src),'Changed delivery')
        checks[stage] = raw['category']
        if raw['reward']!=1:
            return dict(problem=meta['problem'],source=pin,checks=checks,reward=raw['reward'])
    result = review.apply(dict(task=d.name),src,dict(raw,source=pin),prefix)
    checks[gate.VERSION] = result['category']
    return dict(problem=meta['problem'],source=pin,checks=checks,reward=result['reward'])


def controls(prefix):
    with TemporaryDirectory() as tmp:
        src = Path(tmp)/'target.sv'
        for job in tasks():
            meta,bank,d,_,text = job
            row = {}
            for name,program in [('original',text),('edited',gate.fix(d.name,text,meta['trial'])),
                                 *[(k,d.source(k)) for k in bank.engine.design.LEGAL]]:
                src.write_bytes(program.encode())
                row[name] = score(job,src,prefix)
            require(row['original']['checks'].get(gate.VERSION)==review.LABEL and
                    all(row[k]['reward']==1 for k in bank.engine.design.LEGAL),'Gate error')
            yield dict(meta,controls=row)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cmds = cli.add_subparsers(dest='cmd',required=True)
    setup = cmds.add_parser('start')
    test = cmds.add_parser('score')
    audit = cmds.add_parser('audit')
    for op in (setup,test):
        op.add_argument('--trial',required=True)
    for op in (test,audit):
        op.add_argument('--prefix',required=True,type=Path)
    for op in (setup,audit):
        op.add_argument('--out',required=True,type=Path)
    test.add_argument('--src',required=True,type=Path)
    audit.add_argument('--root',required=True,type=Path)
    args = cli.parse_args()
    if args.cmd=='audit':
        args.out.mkdir(parents=True)
        replayed = [row for row,_,_ in overlap.minimal(args.root.parent/'clocked',args.prefix)]
        require(replayed==reduced(),'Different reduced counterexamples')
        print(freeze(args.out/'industry.jsonl',[industry(args.root)]))
        print(freeze(args.out/'repairs.jsonl',controls(args.prefix)))
    else:
        job = consume.single(j for j in tasks() if j[0]['trial']==args.trial)
        if args.cmd=='score':
            print(json.dumps(score(job,args.src,args.prefix)))
        else:
            args.out.mkdir(parents=True)
            (args.out/'spec.md').write_bytes(job[3].encode())
            (args.out/'target.sv').write_bytes(job[4].encode())
